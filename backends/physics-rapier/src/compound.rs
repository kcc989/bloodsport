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
    let parts = shape.as_compound()?.shapes();
    let mut mass = 0.;
    let mut weighted = Vector::zeros();
    let mut items = Vec::with_capacity(parts.len());
    for (pose, child) in parts {
        let local = child.mass_properties(1.).transform_by(pose);
        mass += local.mass();
        weighted += local.local_com.coords * local.mass();
        items.push(local);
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
        .then_some(props)
}

// Compute before mutating live geometry. An explicit mass tensor replaces
// Rapier's density/kg parameter, so keep the original policy for later edits.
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
