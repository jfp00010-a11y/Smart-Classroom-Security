# Smart Classroom Security
**WVU Tech electrical engineering capstone · José Pérez and Will James · Advisor: Prof. Charan Litchfield**

How should a classroom access controller respond when a student approaches alone, a teacher accompanies them, or an emergency interrupts either situation? Our capstone report documents a controller, a monitoring subsystem and backup power. This repository reproduces the team's console experiment from Appendix A and two design figures.

![Prototype architecture from Figure 3](prototype-architecture.png)

## Run the console demonstration
A C11 compiler is sufficient. From this folder, run:

```sh
cc -std=c11 -Wall -Wextra controller.c -o controller
./controller < demo.txt
```

For an interactive run, start `./controller` and enter `H` for help. The sample uses fictional badge values. It starts with the door sensor closed.

| Input event | Observed state | Unlock command |
|---|---|---|
| Launch Appendix A program | LOCKED | No |
| Load sample IDs and scan student S-101 | LOCKED | No |
| Scan teacher T-DEMO | UNLOCKED | Yes |
| Scan S-101 with teacher presence set | UNLOCKED | Yes |
| Activate tamper | TAMPER_LOCKDOWN | No |
| Activate emergency while tamper remains active | EMERGENCY | Yes |

[Full console run](results/console.txt) · [Demo inputs](demo.txt) · [C implementation](controller.c)

## Design and implementation
![Proposed controller states from Figure 50](state-diagram.png)

The design specifies an unlocked normal startup. Appendix A initializes the controller to LOCKED. The console model uses keyboard events for badge scans and keeps teacher presence in memory. Physical proximity, camera detection and door motion need separate hardware tests. Emergency and tamper in the table describe software outputs. Actual egress and power-loss behavior depend on the hardware.

## My contribution and project credits
I co-engineered the system for Raleigh County Schools with Will James. My contributions included designing and simulating the five-state FSM in C, translating the logic to C++ for the ATmega328P, and working with two Bluetooth modules for role-based authorization. I also developed the Raspberry Pi person-detection and streaming pipeline using Python, OpenCV and MobileNet SSD.

The executable artifact here is the team’s Appendix A console program. The diagrams and code come from the team report. The demo input sequence and console capture were prepared for this portfolio. My résumé reports 10 FPS for the camera pipeline. Reproducing that figure requires the camera implementation, hardware configuration and a timed frame count.
