def solution(picks, minerals) :
    tired = {'diamond' : [1, 5, 25], 'iron' : [1, 1, 5], 'stone' : [1, 1, 1]}
    diamond, iron, stone = picks
    minerals = [minerals[i : i + 5] for i in range(0, sum(picks) * 5, 5)]
    answer = 0
    work = []
    for mineral in minerals :
        if not mineral :
            break
        t = [0, 0, 0]
        for m in mineral :
            t = [a + b for a, b in zip(t, tired[m])]
        work.append(t)
        
    work.sort(key = lambda x : -x[2])
    
    for w in work :
        if diamond :
            diamond -= 1
            answer += w[0]
        elif iron :
            iron -= 1
            answer += w[1]
        else :
            answer += w[2]
            
    return answer