from collections import deque

def solution(storage, requests) :
    def is_possible(x, y, visited) :
        visited.add((x, y))
        result = False
        for dx, dy in dr :
            nx, ny = dx + x, dy + y
            if nx < 0 or nx >= n or ny < 0 or ny >= m :
                return True
            if not storage[nx][ny] and (nx, ny) not in visited :
                result = result or is_possible(nx, ny, visited)
        return result
    
    def fork_lift(container) :
        cur_remove = set()
        for i in range(n) :
            for j in range(m) :
                if storage[i][j] == container :
                    if is_possible(i, j, set()) :
                        cur_remove.add((i, j))
                                
        removed.update(cur_remove)
        while cur_remove :
            x, y = cur_remove.pop()
            storage[x][y] = ''
                        
    def crain(container) :
        for i in range(n) :
            for j in range(m) :
                if storage[i][j] == container :
                    storage[i][j] = ''
                    removed.add((i, j))
                    
    n, m = len(storage), len(storage[0])
    remain = n * m
    removed = set()
    dr = ((0, 1), (0, -1), (1, 0), (-1, 0))
    storage = list(map(list, storage))
    
    for request in requests :
        if len(request) == 1 :
            fork_lift(request)
        else :
            crain(request[0])
            
    print(storage)
    return remain - len(removed)