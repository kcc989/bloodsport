# bnav

The navigation engine in Blood, with no C++. It bakes walkable meshes, finds
routes and steers crowds. It is our copy of
[bnav](https://github.com/Joseluk/bnav), a port of
[Recast Navigation](https://github.com/recastnavigation/recastnavigation).
[reuse.json](reuse.json) records the source revision and our changes. Keep
[LICENSE](LICENSE) and [THIRD-PARTY-NOTICES.md](THIRD-PARTY-NOTICES.md) with
every copy.

Games use [bloodsport.nav](../nav), which adds checked input, mesh lifetimes,
tile updates, corridors and saved recipes. Use bnav directly only for a feature
that bloodsport.nav does not have.

The package follows Recast revision 9f4ce64, which is newer than release 1.6.0.
Results for the same scene are equal to that C++ revision to the last bit in
our random test scenes. Release 1.6.0 gives small differences in some scenes.

Run `blood test packages/bnav` to test it.
