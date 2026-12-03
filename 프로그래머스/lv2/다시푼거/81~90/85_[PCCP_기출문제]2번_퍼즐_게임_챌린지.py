def solution(diffs, times, limit) :
    def calc_time(level) :
        require = 0
        for d, (cur, pre) in zip(diffs, ziped_times) :
            require += cur
            if level < d :
                require += (cur + pre) * (d - level)
        return require
    
    ziped_times = list(zip(times, [0] + times[:-1]))
    left, right = 1, max(diffs)
    answer = right
    
    while left <= right :
        mid = (left + right) // 2
        if calc_time(mid) <=  limit :
            answer = mid
            right = mid - 1 
        else :
            left = mid + 1
            
    return answer