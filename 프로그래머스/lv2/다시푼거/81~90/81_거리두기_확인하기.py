def solution(places) :
    def is_safe(place) :
        for i in range(5) :
            for j in range(5) :
                if place[i][j] == 'P' :
                    for dx, dy in dr1 :
                        nx, ny = i + dx, j + dy
                        if nx < 0 or nx >= 5 or ny < 0 or ny >= 5 :
                            continue
                        if place[nx][ny] == 'P' :
                            return 0
                    for dr in dr2.keys() :
                        dx, dy = dr
                        nx, ny = i + dx, j + dy
                        if nx < 0 or nx >= 5 or ny < 0 or ny >= 5 :
                            continue
                        if place[nx][ny] == 'P' :
                            for cx, cy in dr2[dr] :
                                cnx, cny = i + cx, j + cy
                                if cnx < 0 or cnx >= 5 or cny < 0 or cny >= 5 :
                                    continue
                                if place[cnx][cny] == 'O' :
                                    return 0
                                    
        return 1
                    
    dr1 = ((0, 1), (0, -1), (1, 0), (-1, 0))
    dr2 = {(1, 1) : [(0, 1), (1, 0)], (-1, -1) : [(-1, 0), (0, -1)], (1, -1) : [(1, 0), (0, -1)], (-1, 1) : [(-1, 0), (0, 1)], (0, 2) : [(0, 1)], (2, 0) : [(1, 0)], (0, -2) : [(0, -1)], (-2, 0) : [(-1, 0)]}
    
    return [is_safe(p) for p in places]