# Algorithms

Every implementation exposes the same Python function signature:

```python
plan(grid, start, goal, config) -> SearchResult
```

- `a_star/`: A* for 2D and 3D grids.
- `aco/`: ACO for 2D and 3D grids.
- `jps/`: Jump Point Search for 2D grids.
- `theta/`: Theta* adapter for 2D and 3D grids.

Use `algorithms.registry.get_algorithm("jps")` or `ALGORITHMS["jps"]` to run an implementation programmatically.
