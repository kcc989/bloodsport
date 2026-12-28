//! Parry 0.17.6 adds the outer product in construct_shifted_inertia_matrix.
//! Combine the transformed child tensors here using the parallel-axis theorem.
//! Rapier still owns integration, contacts and constraint solving.
use super::World;
use rapier3d::{na::Matrix3, prelude::*};

#[derive(Copy, Clone, serde::Serialize, serde::Deserialize)]
pub(super) enum Policy {
    Density(f32),
    Kilograms(f32),
}

impl Policy {
    pub(super) fn new(amount: f32, fixed: u32) -> Self {
        if fixed == 0 {
            Self::Density(amount)
        } else {
            Self::Kilograms(amount)
        }
    }

    pub(super) fn valid(self) -> bool {
        match self {
            Self::Density(0.) => true,
            Self::Density(v) | Self::Kilograms(v) => (1e-6..=1e6).contains(&v),
        }
    }

    // Rapier exposes the effective mass and density but keeps their source
    // private. On an unmodified collider, compare two known volumes on a
    // detached clone. Fixed kilograms never scale. No live state is changed.
    fn original(co: &Collider) -> Self {
        let mut probe = co.clone();
        probe.set_shape(SharedShape::cuboid(0.5, 0.5, 0.5));
        let amount = probe.mass();
        probe.set_shape(SharedShape::cuboid(1., 0.5, 0.5));
        if amount != 0. && amount == probe.mass() {
            Self::Kilograms(amount)
        } else {
            Self::Density(amount)
        }
    }
}

fn properties(shape: &dyn Shape, policy: Policy) -> Option<MassProperties> {
    let (props, _) = combine(
        shape
            .as_compound()?
            .shapes()
            .iter()
            .map(|(pose, child)| child.mass_properties(1.).transform_by(pose))
            .collect(),
        policy,
    )?;
    Some(props)
}

fn combine(items: Vec<MassProperties>, policy: Policy) -> Option<(MassProperties, Matrix3<f32>)> {
    let mut mass = 0.;
    let mut weighted = Vector::zeros();
    for local in &items {
        mass += local.mass();
        weighted += local.local_com.coords * local.mass();
    }
    if !(mass > 0. && mass.is_finite()) {
        return None;
    }
    let center = Point::from(weighted / mass);
    let mut inertia = Matrix3::zeros();
    for item in items {
        let r = item.local_com - center;
        inertia += item.reconstruct_inertia_matrix()
            + (Matrix3::identity() * r.norm_squared() - r * r.transpose()) * item.mass();
    }
    let amount = match policy {
        Policy::Density(v) => mass * v,
        Policy::Kilograms(v) => v,
    };
    inertia *= amount / mass;
    if !amount.is_finite() || !inertia.iter().all(|v| v.is_finite()) {
        return None;
    }
    let props = MassProperties::with_inertia_matrix(center, amount, inertia);
    props
        .inv_principal_inertia_sqrt
        .iter()
        .all(|x| x.is_finite())
        .then_some((props, inertia))
}

// Compute before mutating live geometry. An explicit mass tensor replaces
// Rapier's density/kg parameter, so keep the original policy for later edits.
#[derive(Clone, Copy)]
pub(super) struct Update(Policy, Option<MassProperties>);
impl Update {
    pub(super) fn new(shape: &dyn Shape, p: Policy) -> Option<Self> {
        let props = if shape.as_compound().is_some() && !matches!(p, Policy::Density(0.)) {
            Some(properties(shape, p)?)
        } else {
            None
        };
        Some(Self(p, props))
    }
    pub(super) fn replacement(
        w: &World,
        h: ColliderHandle,
        shape: &dyn Shape,
    ) -> Option<Option<Self>> {
        let policy = w.compound_mass.get(&h.into_raw_parts()).copied();
        if policy.is_none() && shape.as_compound().is_none() {
            return Some(None);
        }
        Self::new(
            shape,
            policy.unwrap_or_else(|| Policy::original(&w.shapes[h])),
        )
        .map(Some)
    }
    pub(super) fn apply(self, w: &mut World, h: ColliderHandle) {
        let key = h.into_raw_parts();
        if let Some(props) = self.1 {
            w.shapes[h].set_mass_properties(props);
            w.compound_mass.insert(key, self.0);
        } else {
            w.compound_mass.remove(&key);
            match self.0 {
                Policy::Density(v) => w.shapes[h].set_density(v),
                Policy::Kilograms(v) => w.shapes[h].set_mass(v),
            }
        }
    }
}

pub(super) struct Entry {
    key: u32,
    token: u64,
    revision: u64,
    policy: Policy,
}

#[no_mangle]
pub extern "C" fn bsp_mass_revision(w: u32, key: u32, token: u64) -> u64 {
    super::with(w, |s| {
        s.resolve(key, token)?;
        Some(s.revisions.get(&token).copied().unwrap_or(1))
    })
}

// Per-world scratch only. Every complete Blood request starts at index 0.
// Recheck identities, revisions and current mass state at commit.
#[no_mangle]
pub extern "C" fn bsp_mass_entry(
    w: u32,
    key: u32,
    index: u32,
    token: u64,
    revision: u64,
    amount: f32,
    fixed: u32,
) -> u32 {
    super::with(w, |s| {
        if index == 0 {
            s.recipe.clear();
        }
        let policy = Policy::new(amount, fixed);
        if index as usize != s.recipe.len() || index >= 4096 || fixed > 1 || !policy.valid() {
            return None;
        }
        s.recipe.push(Entry {
            key,
            token,
            revision,
            policy,
        });
        Some(1)
    })
}

#[no_mangle]
pub extern "C" fn bsp_rebake(w: u32, key: u32, count: u32, momentum: u32) -> u32 {
    super::with(w, |s| {
        let entries = std::mem::take(&mut s.recipe);
        if count == 0 || count as usize != entries.len() || momentum > 1 {
            return None;
        }
        bake(s, key, Some(&entries), momentum == 1)
    })
}

#[no_mangle]
pub extern "C" fn bsp_bake_inertia(w: u32, key: u32) -> u32 {
    super::with(w, |s| bake(s, key, None, false))
}

fn bake(s: &mut World, key: u32, recipe: Option<&[Entry]>, momentum: bool) -> Option<u32> {
    let h = s.ids.get(&key)?.0;
    let body = &s.bodies[h];
    let extra = body.mass_properties().additional_local_mprops.as_deref();
    if !body.is_dynamic() {
        return None;
    }
    if let Some(entries) = recipe {
        if entries.len() != body.colliders().len()
            || !matches!(extra,Some(RigidBodyAdditionalMassProps::MassProps(m)) if m.mass()>0.)
        {
            return None;
        }
    } else if extra.is_some_and(|m| *m != RigidBodyAdditionalMassProps::default()) {
        return None;
    }
    let mut empty = MassProperties::default();
    let mut parts = Vec::with_capacity(body.colliders().len());
    for (i, &handle) in body.colliders().iter().enumerate() {
        let co = &s.shapes[handle];
        if !co.is_enabled() {
            return None;
        }
        let pose = co.position_wrt_parent()?;
        empty += MassProperties::default().transform_by(pose);
        let local = if let Some(entries) = recipe {
            let e = &entries[i];
            if e.key != key
                || e.token != super::colliders::token(handle)
                || e.revision != s.revisions.get(&e.token).copied().unwrap_or(1)
                || co.mass() != 0.
            {
                return None;
            }
            let update = Update::new(co.shape(), e.policy)?;
            if let Some(props) = update.1 {
                props
            } else {
                let mut probe = co.clone();
                match e.policy {
                    Policy::Density(d) => probe.set_density(d),
                    Policy::Kilograms(m) => probe.set_mass(m),
                }
                probe.mass_properties()
            }
        } else {
            co.mass_properties()
        };
        if local.mass() != 0. {
            parts.push(local.transform_by(pose));
        }
    }
    let (props, tensor) = combine(parts, Policy::Density(1.))?;
    if !props.local_com.iter().all(|x| x.is_finite())
        || !props.inv_principal_inertia_sqrt.iter().all(|x| *x > 0.)
    {
        return None;
    }
    // Mirror Rapier 0.22 recomputation. Even zero-density shapes carry
    // local poses, so adding extra mass can diagonalize a second time.
    // Reject ill-conditioned results before consuming any settings.
    let realized = empty + props;
    let residual = tensor * realized.reconstruct_inverse_inertia_matrix() - Matrix3::identity();
    if !residual.iter().all(|v| v.abs() <= 0.005) {
        return None;
    }
    // In local axes, conserve P and angular momentum about the unchanged
    // body origin. The COM shift changes the orbital part by delta x P.
    let velocities = if momentum {
        let old = &body.mass_properties().local_mprops;
        let r = body.rotation();
        let p = r.inverse_transform_vector(body.linvel()) * old.mass();
        let spin = old.reconstruct_inertia_matrix() * r.inverse_transform_vector(body.angvel());
        let target = spin + (old.local_com - realized.local_com).cross(&p);
        let v = r.transform_vector(&(p / realized.mass()));
        let omega = r.transform_vector(&(realized.reconstruct_inverse_inertia_matrix() * target));
        if !super::bounded(v.as_slice()) || !super::bounded(omega.as_slice()) {
            return None;
        }
        Some((v, omega))
    } else {
        None
    };
    for &handle in body.colliders() {
        s.shapes[handle].set_density(0.);
        s.compound_mass.remove(&handle.into_raw_parts());
    }
    s.bodies[h].set_additional_mass_properties(props, true);
    s.bodies[h].recompute_mass_properties_from_colliders(&s.shapes);
    if let Some((v, omega)) = velocities {
        s.bodies[h].set_linvel(v, true);
        s.bodies[h].set_angvel(omega, true);
    }
    Some(1)
}
