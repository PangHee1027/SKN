function calcSum() {
    let sum = 0;
    for (let i = 1; i <= 10; i ++) {
        sum += i;
    }

    return sum;
}

console.log(`1 ~ 10 까지의 합 : ${calcSum()}`);