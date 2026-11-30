def solution(enroll, referral, seller, amount):
    parent = dict(zip(enroll, referral))
    income = {name: 0 for name in enroll}

    for s, a in zip(seller, amount):
        curr = s
        money = a * 100
        while curr != '-' and money > 0:
            commission = money // 10
            income[curr] += money - commission
            curr = parent[curr]
            money = commission

    return [income[name] for name in enroll]