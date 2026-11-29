#include <SoftwareSerial.h>
SoftwareSerial BTSerial(2, 3);

void setup() {
  BTSerial.begin(9600);
}

void loop() {
  BTSerial.println("ID:TEACHER_PRESENT");
  delay(1000);
}
