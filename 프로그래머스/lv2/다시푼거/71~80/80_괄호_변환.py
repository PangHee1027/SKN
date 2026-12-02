def solution(p) :
    def split_parentheses(string) :
        count = 0
        stack = []
        for i, s in enumerate(string) :
            stack.append(s)
            if s == '(' :
                count += 1
            else :
                count -= 1
            if not count :
                return stack, string[i + 1 :]
            
    def is_correct(string) :
        count = 0
        for s in string :
            if s == '(' :
                count += 1
            else :
                count -= 1
            if count < 0 :
                return False
        if count :
            return False
        return True
    
    def reverse_parentheses(string) :
        r_p = {'(' : ')', ')' : '('}
        return [r_p[x] for x in string]
    
    def make_correct_parentheses(v) :
        # 1. 입력이 빈 문자열인 경우, 빈 문자열을 반환합니다.
        if not v :
            return ''
        # 2. 문자열 w를 두 "균형잡힌 괄호 문자열" u, v로 분리합니다. 단, u는 "균형잡힌 괄호 문자열"로 더 이상 분리할 수 없어야 하며, v는 빈 문자열이 될 수 있습니다.
        u, v = split_parentheses(v)
        # 3. 문자열 u가 "올바른 괄호 문자열" 이라면 문자열 v에 대해 1단계부터 다시 수행합니다. 
        if is_correct(u) :
            ## 3-1. 수행한 결과 문자열을 u에 이어 붙인 후 반환합니다.
            u += make_correct_parentheses(v)
            return u
        # 4. 문자열 u가 "올바른 괄호 문자열"이 아니라면 아래 과정을 수행합니다.
        else :
            ## 4-1. 빈 문자열에 첫 번째 문자로 '('를 붙입니다. 
            result = ['(']
            ## 4-2. 문자열 v에 대해 1단계부터 재귀적으로 수행한 결과 문자열을 이어 붙입니다.
            result += make_correct_parentheses(v)
            ## 4-3. ')'를 다시 붙입니다. 
            result += [')']
            ## 4-4. u의 첫 번째와 마지막 문자를 제거하고, 나머지 문자열의 괄호 방향을 뒤집어서 뒤에 붙입니다.
            result += reverse_parentheses(u[1:-1])
            ## 4-5. 생성된 문자열을 반환합니다.
            return result
    
    return "".join(make_correct_parentheses(list(p)))