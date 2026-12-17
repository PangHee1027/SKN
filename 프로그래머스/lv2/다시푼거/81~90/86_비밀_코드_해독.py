from itertools import combinations

def solution(n, q, ans) :
    possible = set(combinations(range(1, n + 1), 5))
    for query, answer in zip(q, ans) :
        q_set = set(query)
        
        possible = {p for p in possible if len(q_set.intersection(p)) == answer}
        
    return len(possible)