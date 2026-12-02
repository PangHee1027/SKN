def solution(n) :
    def hanoi(start, end, via, k) :
        if k == 1 :
            return [[start, end]]
        else :
            return hanoi(start, via, end, k - 1) + [[start, end]] + hanoi(via, end, start, k - 1)
        
    return hanoi(1, 3, 2, n)