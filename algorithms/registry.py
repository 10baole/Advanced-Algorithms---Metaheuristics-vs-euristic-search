from algorithms.a_star.a_star import plan as astar_plan
from algorithms.aco.aco import plan as aco_plan
from algorithms.jps.jps import plan as jps_plan
from algorithms.theta.theta_star import plan as theta_plan

ALGORITHMS = {
    "a_star": astar_plan,
    "aco": aco_plan,
    "jps": jps_plan,
    "theta": theta_plan,
}


def get_algorithm(name: str):
    key = name.lower().replace("-", "_")
    if key not in ALGORITHMS:
        raise KeyError(f"Unknown algorithm {name}. Choose from: {', '.join(ALGORITHMS)}")
    return ALGORITHMS[key]
