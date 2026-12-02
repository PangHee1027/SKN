def solution(board):
    answer = 0
    dr = ((-1, -1), (-1, 0), (0, -1))
    n, m = len(board), len(board[0])
    
    for i in range(n) :
        for j in range(m) :
            if board[i][j] :
                cur_min = float('inf')
                for dx, dy in dr :
                    nx, ny = i + dx, j + dy
                    if nx < 0 or nx >= n or ny < 0 or ny >= m :
                        cur_min = 0
                        break
                    else :
                        cur_min = min(cur_min, board[nx][ny])
                if cur_min == float('inf') :
                    continue
                board[i][j] += cur_min
                answer = max(answer, board[i][j])
                
    return answer ** 2