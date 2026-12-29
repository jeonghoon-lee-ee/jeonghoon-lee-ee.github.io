# Telling rain from a hand on a car door

Internship at Hyundai Motor, Namyang R&D Center, September 2025 to February 2026. C, Python, Simulink.

Some car doors unlock when you touch the handle, and to a sensor, running water can look like a hand. The handle I worked on had two sensors, judged by three limits that had been set by trial and error.

I wrote a Python tool that plots both sensors live, recorded bare hands, gloves and water, and ran clustering on the data. One straight line could do the job of all three limits. I then moved the algorithm from Simulink into C firmware.

| | Test conditions passed |
|---|---|
| Existing system | 1 of 6 |
| New logic | 6 of 6 |

In the other five, the existing system failed on and off.

There are no files here. The code and the recordings belong to Hyundai Motor.

## Paper

**도어 핸들 하이브리드 터치 센서 물·인체 구분 감지 알고리즘 개발**

An algorithm that tells water from a human touch on a door handle with two sensors. KSAE 2026 Autumn Conference, pages 1442 to 1449, oral presentation. I am one of 14 authors. It won an [Outstanding Paper Award](https://ksae.org/bbs/?code=notice&mode=view&number=71839).
