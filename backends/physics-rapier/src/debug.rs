//! Extract Rapier collider wireframes without graphics dependencies.
use super::with;
use rapier3d::{
    parry::shape::ShapeType,
    pipeline::{DebugRenderBackend, DebugRenderMode, DebugRenderObject, DebugRenderPipeline},
    prelude::*,
};

pub(super) struct Line {
    body: u32,
    start: Point<Real>,
    end: Point<Real>,
}

struct Collector<'a> {
    mask: u32,
    limit: usize,
    truncated: bool,
    lines: &'a mut Vec<Line>,
}

impl DebugRenderBackend for Collector<'_> {
    fn filter_object(&self, object: DebugRenderObject) -> bool {
        matches!(object,DebugRenderObject::Collider(_,co) if !self.truncated && co.collision_groups().memberships.bits() & self.mask != 0)
    }
    fn draw_line(
        &mut self,
        object: DebugRenderObject,
        start: Point<Real>,
        end: Point<Real>,
        _: [f32; 4],
    ) {
        if let DebugRenderObject::Collider(_, co) = object {
            if self.lines.len() >= self.limit {
                self.truncated = true;
                return;
            }
            self.lines.push(Line {
                body: co.user_data as u32,
                start,
                end,
            });
        }
    }
}

#[no_mangle]
pub extern "C" fn bsp_lines(w: u32, mask: u32, limit: u32) -> u32 {
    with(w, |s| {
        if !(1..=262144).contains(&limit) {
            return None;
        }
        s.lines.clear();
        let mut collector = Collector {
            mask,
            limit: limit as usize,
            truncated: false,
            lines: &mut s.lines,
        };
        let mut pipeline =
            DebugRenderPipeline::new(Default::default(), DebugRenderMode::COLLIDER_SHAPES);
        pipeline.render_colliders(&mut collector, &s.bodies, &s.shapes);
        Some(1 + (collector.lines.len() as u32) * 2 + u32::from(collector.truncated))
    })
}

#[no_mangle]
pub extern "C" fn bsp_line(w: u32, i: u32, field: u32) -> u32 {
    with(w, |s| {
        let line = s.lines.get(i as usize)?;
        Some(match field {
            0 => line.body,
            1..=3 => line.start[(field - 1) as usize].to_bits(),
            4..=6 => line.end[(field - 4) as usize].to_bits(),
            _ => return None,
        })
    })
}

#[no_mangle]
pub extern "C" fn bsp_bounds(w: u32, key: u32, field: u32) -> u32 {
    bsp_shape_bounds(w, key, 0, field)
}

#[no_mangle]
pub extern "C" fn bsp_shape_bounds(w: u32, key: u32, token: u64, field: u32) -> u32 {
    with(w, |s| {
        let co = &s.shapes[if token == 0 {
            s.ids.get(&key)?.1
        } else {
            s.resolve(key, token)?
        }];
        Some(match field {
            0 => match co.shape().shape_type() {
                ShapeType::Ball => 1,
                ShapeType::Cuboid => 2,
                ShapeType::Capsule => 3,
                ShapeType::ConvexPolyhedron => 4,
                ShapeType::TriMesh => 5,
                ShapeType::HeightField => 6,
                ShapeType::Compound => 7,
                _ => return None,
            },
            1..=3 => co.compute_aabb().mins[(field - 1) as usize].to_bits(),
            4..=6 => co.compute_aabb().maxs[(field - 4) as usize].to_bits(),
            7 => u32::from(co.is_sensor()),
            8 => co.collision_groups().memberships.bits(),
            _ => return None,
        })
    })
}
