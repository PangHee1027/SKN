def solution(rows, columns, queries) :
    board = [[columns * i + j + 1 for j in range(columns)] for i in range(rows)]
    answer = []
    for r1, c1, r2, c2 in queries :
        r1, r2, c1, c2 = r1 - 1, r2 - 1, c1 - 1, c2 - 1
        cur_min = board[r1][c1]
        pre = board[r1][c1]
        for i in range(c1 + 1, c2 + 1) :
            board[r1][i], pre = pre, board[r1][i]
            cur_min = min(pre, cur_min)
        for i in range(r1 + 1, r2 + 1) :
            board[i][c2], pre = pre, board[i][c2]
            cur_min = min(pre, cur_min)
        for i in range(c2 - 1, c1 - 1, -1) :
            board[r2][i], pre = pre, board[r2][i]
            cur_min = min(pre, cur_min)
        for i in range(r2 - 1, r1 - 1, -1) :
            board[i][c1], pre = pre, board[i][c1]
            cur_min = min(pre, cur_min)
        answer.append(cur_min)
        
    return answer