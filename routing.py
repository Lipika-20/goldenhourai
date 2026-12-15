"""CO3: A* search for the best (capable, has-beds) hospital by travel time, on a city's demo graph."""
import heapq, math
from data import CITIES

def astar(city, start, goals):
    """goals: {hospital_node: extra_minutes_penalty}. A virtual GOAL node makes capacity part of the path cost."""
    if not goals: return None
    nodes, graph = CITIES[city]["nodes"], CITIES[city]["graph"]
    h = lambda n: 0 if n == "GOAL" else min(math.dist(nodes[n], nodes[g]) for g in goals)   # 1 min/km: admissible
    pq, best = [(h(start), 0.0, start, [start])], {}
    while pq:
        f, g, n, path = heapq.heappop(pq)
        if n == "GOAL":
            return {"hospital": path[-2], "path": path[:-1], "minutes": round(g, 1)}
        if best.get(n, 1e9) <= g: continue
        best[n] = g
        nbrs = list(graph.get(n, []))
        if n in goals: nbrs.append(("GOAL", goals[n]))
        for nb, c in nbrs:
            heapq.heappush(pq, (g + c + h(nb), g + c, nb, path + [nb]))
    return None
