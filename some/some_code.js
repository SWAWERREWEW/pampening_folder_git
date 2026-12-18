function напечатать(a) {console.log(a);}
/*
alert("You can open F12 → Console");
let parem_first = "genshin impact🚩";
console.log(parem_first);
let parem_calc_part = 2 + 3 ;
<!--                 -------    -->
let parem_main_part =   5   ;
console.log(parem_calc_part/parem_main_part);
let result_calculation = parem_calc_part / parem_main_part;
console.log("efe");


let some_calc_part = prompt("Числитель");
let some_main_part = prompt("Знаминатель");
alert("Результат" + some_calc_part/some_main_part);

let some_input = prompt('Что:');
console.log("Было напечатано " + some_input);


let some_confirm = confirm("Ваш ответ на вопрос");
// some_confirm = input("Ваш ответ на вопрос")
console.log("some_confirm = " + some_confirm);

let some_number = 0;
for(let i=0; i<9;i++){some_number++}
console.log(some_number);

let magic_condition = some_confirm ? 200 : 404;
console.log(magic_condition);

let какоето_число = 34;

let разряд = (0 <= какоето_число && какоето_число <= 9 ) ? "первый разряд" :
(какоето_число <= 99 && какоето_число >= 10) ? "второй разряд" : "Чёт много";

console.log("число " + какоето_число + " имеет " + разряд);


let question = prompt("Сколько будет 2+2?");
(question == 4) ? alert("Верно") : alert("Чё");


let some_string = "ewfeioghjiojdisjgioaoijsdoiasjdisdjijoireirjeoirejfqrhhfdbvc";
let count_a = 0;

for(let i=0;i<some_string.length;i++){
if(some_string[i] == "i"){count_a++}  }

console.log(count_a);

pri("eeee");

let x = 1.175;
let f = Math.cos(x) + x**3 - 2;
pri(f);

let x1 = 1.1625;
let f1 = Math.cos(x1) + x1**3 - 2;
pri(f1);



let x = 1.17053
;
let part_some_wtf = Math.cos(x) + x**3 - 2
;
let part_f = - Math.sin(x) + 3 * x**2
pri("f = " + part_some_wtf);
pri("'f = " + part_f);
pri(1.126 - 1.147);


let xnew = x - (  (x-2) * part_some_wtf )/(  part_some_wtf - 5.58  )
;
pri("xnew = " + xnew);
pri(x - xnew);

let xn_1 = 1.170;
let fxn_1 = Math.cos(xn_1) + xn_1**3 - 2;
let xn = 1.173;
let fxn = Math.cos(xn) + xn**3 - 2;

let xnew = xn - (  (xn - xn_1) * fxn  )/(  fxn - fxn_1  );
pri("xnew = " + xnew);
pri("en = " + (xn - xnew));
pri("fxnew = " + (Math.cos(xnew) + xnew**3 - 2));
*/

let x1 = 0.12164749746331005
; let x2 = -1.13100210015833
; let x3 = -0.83176690015446
; let x4 = 0.50123855108378
;

напечатать("Итерация 7");
let x1_new = 0.23 * x2 - 0.17 * x3 + 0.06 * x4 + 0.21
; напечатать("x1_new = " + x1_new);
let x2_new = 0.52 * x1 + 0.12 * x3 + 0.17 * x4 - 1.18
; напечатать("x2_new = " + x2_new);
let x3_new = 0.16 * x1 - 0.18 * x2 + 0.21 * x3 - 0.88
; напечатать("x3_new = " + x3_new);
let x4_new = 0.11 * x1 + 0.21 * x2 + 0.03 * x3 + 0.02 * x4 + 0.74
; напечатать("x4_new = " + x4_new);
let condition1 = (0.81/(1-0.81))*(x1_new - x1)
; напечатать("Условие для x1 = " + condition1);
let condition2 = (0.81/(1-0.81))*(x2_new - x2)
; напечатать("Условие для x2 = " + condition2);
let condition3 = (0.81/(1-0.81))*(x3_new - x3)
; напечатать("Условие для x3 = " + condition3);
let condition4 = (0.81/(1-0.81))*(x4_new - x4)
; напечатать("Условие для x4 = " + condition4);

