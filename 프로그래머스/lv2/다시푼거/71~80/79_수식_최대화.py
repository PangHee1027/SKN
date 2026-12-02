from itertools import permutations
import re

def solution(expression) :
    operators = {'*', '-', '+'}
    expression = [int(x) if x.isdecimal() else x for x in re.split(r'(\*|\-|\+)', expression)]
    max_result = 0
    for permutation in permutations(operators, 3) :
        cur_exp = [x for x in expression]
        for op in permutation :
            stack = []
            for x in cur_exp :
                if stack and stack[-1] == op :
                    stack.pop()
                    match op :
                        case '*' :
                            stack[-1] *= x
                        case '-' :
                            stack[-1] -= x
                        case '+' :
                            stack[-1] += x
                    continue
                stack.append(x)
            cur_exp = [x for x in stack]
        max_result = max(max_result, abs(cur_exp[0]))
    return max_result