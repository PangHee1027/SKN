function greet(name) {
    console.log(`반갑다 ${name}`);
}

function processUserInput(callback) {
    const userName = '이재현';
    callback(userName);
}

processUserInput(greet);