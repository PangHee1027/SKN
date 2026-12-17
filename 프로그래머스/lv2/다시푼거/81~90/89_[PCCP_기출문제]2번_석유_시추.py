from collections import deque

def solution(land) :
    n, m = len(land), len(land[0])
    oil = [0] * m
    dr = ((1, 0), (-1, 0), (0, 1), (0, -1))
    dq = deque()
    
    for i in range(n) :
        for j in range(m) :
            if land[i][j] :
                col = set()
                dq.append((i, j))
                count = 0
                while dq :
                    x, y = dq.popleft()
                    if not land[x][y] :
                        continue
                    col.add(y)
                    count += land[x][y]
                    land[x][y] = 0
                    for dx, dy in dr :
                        nx, ny = x + dx, y + dy
                        if nx < 0 or nx >= n or ny < 0 or ny >= m :
                            continue
                        if land[nx][ny] :
                            dq.append((nx, ny))
                for c in col :
                    oil[c] += count
    
    return max(oil)