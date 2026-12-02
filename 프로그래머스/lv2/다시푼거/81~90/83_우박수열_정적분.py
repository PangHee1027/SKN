def solution(k, ranges) :
    def get_collatz(n) :
        result = [n]
        while n > 1 :
            if n % 2 :
                n = n * 3 + 1
            else :
                n //= 2
            result.append(n)
        return result
    
    def get_integral(start, end) :
        result = 0
        for i in range(start, end - 1) :
            result += (collatz[i] + collatz[i + 1]) / 2
        return result
    
    collatz = get_collatz(k)
    n = len(collatz)
    answer = []
    
    for start, end in ranges :
        end += n
        if end < start + 1 :
            answer.append(-1.0)
        elif end == start + 1 :
            answer.append(0.0)
        else :
            answer.append(get_integral(start, end))
    
    return answer