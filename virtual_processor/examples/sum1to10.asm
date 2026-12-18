; Sum integers 1..10 into r0 (expected: 55)
move r0, 0
move r1, 1
move r2, 10
move r3, 1
loop:
add r0, r1
add r1, r3
sub r2, r3
jne loop
halt
