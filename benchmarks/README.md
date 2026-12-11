# Shared benchmark protocol

This directory contains protocol and comparison documentation.

All algorithms should consume the same MovingAI scenarios where dimensions and formats allow:

- Dragon Age Origins: 2D grids
- StarCraft: 2D grids
- Warframe: 3D voxel maps

Store scenario manifests and per-query records in `results/`. A future comparison runner should join records by benchmark family, map, and scenario rather than only by row number.
