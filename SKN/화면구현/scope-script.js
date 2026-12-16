// 'Crtl'를 사용 -> 해당 언어에 적합한 주석 처리 자동 실행

// 전역 변수 생성
let goldPrice = 1000;

// 함수 정의
function jewlryStore()
{
    // 지역변수 생성
    let silverPrice = 500;

    console.log("--- 함수 블록 내부에서 가격 확인 ---");
    console.log("금값(전역):", goldPrice);
    console.log("은값(지역):", silverPrice);

    if (goldPrice > 500)
    {
        // 지역 변수 생성 (if 조건문 내부에서만 사용 가능)
        let diamondPrice = 5000;

        console.log("함수 블록 내부의 조건문 블록안에서 가격 확인");
        console.log("다이아(지역):", diamondPrice);
        console.log("은값(상위 블록):", silverPrice);
    }
    // console.log('다이아 : ', diamondPrice)
}

// 함수 실행
jewlryStore();

console.log('전역에서 확인')
console.log("금값(전역):", goldPrice);
// console.log("은값(전역):", silverPrice);