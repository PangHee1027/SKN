function calcSum(n) {
    let sum = 0;
    for (let i = 1; i <= n; i ++) {
        sum += i;
    }

    return sum;
}

console.log(`1 ~ ${100} 까지의 합 : ${calcSum(100)}`);