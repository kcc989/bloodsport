# bbox3d

A 3D rigid body physics engine in Blood, with no Rust and no C. It is our copy
of [bbox3d](https://github.com/Joseluk/bbox3d), a rework of
[Box3D](https://github.com/erincatto/box3d). [reuse.json](reuse.json) records
the source revision and our changes. Keep [LICENSE](LICENSE) and
[THIRD-PARTY-NOTICES.md](THIRD-PARTY-NOTICES.md) with every copy.

[physics](../physics) is the API for games and uses this engine. You can also
use the engine directly:

```blood
let world = bbox3d.World.new(bbox3d.WorldDef {})?
let ball = world.create_body(bbox3d.BodyDef { body_type: .Dynamic, position: bbox3d.Pos.new(0.0, 4.0, 0.0) })?
let _ = world.create_sphere(ball, bbox3d.ShapeDef {}, bbox3d.Sphere { radius: 0.5 })?
world.step(1.0 / 60.0, 4)?
```

The application owns the `World` value. To keep one between browser calls, put
it in `std.hot`, as [Topple](../../examples/topple/lib.blood) does.

Know these rules when you come from Rapier:

- A force acts for one step only.
- `cast_ray_first` hits a shape that the ray starts in and the back of a triangle,
  as Rapier does. `cast_ray_closest` hits neither.
- A ray hits sensors.
- Triangle meshes have no mass. Height fields and compounds are only for static
  bodies. `create_compound_parts` puts each child of a compound on a body that moves.
- `set_filter` says what a shape touches, and `set_push_filter` what it pushes. Two
  shapes that touch and do not push still have contact events.
- `BodyDef.locks` and `set_locks` lock axes of the world.
- A round shape that moves fast rolls over the inner edges of a floor made of
  boxes. This does not cover the children of a compound.
- When a wall stops a fast body in the middle of a step, the bodies on its joints wait
  with it. A joint can open by 5 mm for this.
- Contacts are soft, so a tall stack sinks a little. More substeps and a higher
  `contact_hertz` make it stiffer.

These are for what one often needs in a game:

| Task | Function |
| --- | --- |
| Walk, climb steps and slopes, stay on the ground | `move_character` |
| The same, and push bodies | `push_with_character` |
| Take a character out of what it overlaps | `free_character` |
| Ask if there is room | `fits`, `blockers`, `body_fits` |
| Sweep against targets that move | `cast_shape_at_moving` |
| Conveyor, one-way platform, friction of one pair | `set_contact_rule` |

Run `blood test packages/bbox3d` to test it.
