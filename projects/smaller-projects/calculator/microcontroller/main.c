#include <stdio.h>
#include <ctype.h>
#include <stdlib.h>
#include <assert.h>
#include <avr/io.h>
#include <stdbool.h>
#include <util/delay.h>
#include <avr/interrupt.h>

#include "stack.h"
#include "firmware.h"
#include "calculator.h"

#define BUFFER_SIZE 128

// Buffer for keypad input (circular buffer implementation)
volatile char input_buffer[BUFFER_SIZE];
volatile int write_index = 0;
volatile int read_index = 0;

// Last pressed key from keypad (used in interrupt routines)
volatile char last_key = 0;

// Flag indicating if a key was pressed and is ready to be processed
volatile uint8_t key_ready = 0;

// Flag indicating keypad interrupt occurrence
volatile uint8_t key_interrupt_flag = 0;

// Row number where the keypad interrupt occurred
volatile uint8_t key_interrupt_row = 0;

// Keypad layout mapping (rows × columns)
const char keys[4][5] = {
	{'7','8','9','+','C'},
	{'4','5','6','-','('},
	{'1','2','3','*',')'},
	{'0','.','^','/','='}
};

// Initialize keypad GPIO pins and configure external interrupts
// - Configure keypad rows as inputs with internal pull-up resistors
// - Configure keypad columns as outputs (initially low)
// - Set external interrupts to trigger on falling edge for row pins
void keypad_init(void) {
	cli();  // Disable global interrupts during setup

	// Interrupt Control Register

	EIMSK |= ((1<<4)|(1<<5)|(1<<6)|(1<<7)); //enable External Interrupt 7
	EICRB &= ~((1<<7) | (1<<6) | (1<<5) | (1<<4) | (1<<3) | (1<<2) | (1<<1) | (1<<0)); //clear
	EICRB |= ((1<<7) | (1<<5) | (1<<3) | (1<<1)); //falling edge -> ISCn0:0 / ISCn1:1

	// Button Input Register

	PORTA &= ~((1<<0)|(1<<1)|(1<<2)|(1<<3)|(1<<4)); //0
	DDRA |= ((1<<0)|(1<<1)|(1<<2)|(1<<3)|(1<<4)); //1
	//Port A4: output low mode (DDR:1, PORT:0)
	DDRE &= ~((1<<4)|(1<<5)|(1<<6)|(1<<7)); //0
	PORTE |= ((1<<4)|(1<<5)|(1<<6)|(1<<7)); //1
	SFIOR &= ~(1<<PUD); //0
	//Port E6,7: pull up & input mode (DDR: 0, PORT:1, PUD:0)

	sei();  // Enable global interrupts after setup
}

// ISR for keypad row 0 interrupt (INT4 vector)
// - Set interrupt flag and record interrupting row (0)
ISR(INT4_vect) {
	
	if(!key_interrupt_flag)
		key_interrupt_flag = 1;
		key_interrupt_row = 0;

}

// ISR for keypad row 1 interrupt (INT5 vector)
// - Set interrupt flag and record interrupting row (1)
ISR(INT5_vect) {

	if(!key_interrupt_flag)
		key_interrupt_flag = 1;
		key_interrupt_row = 1;

}

// ISR for keypad row 2 interrupt (INT6 vector)
// - Set interrupt flag and record interrupting row (2)
ISR(INT6_vect) {
	
	if(!key_interrupt_flag)
		key_interrupt_flag = 1;
		key_interrupt_row = 2;

}

// ISR for keypad row 3 interrupt (INT7 vector)
// - Set interrupt flag and record interrupting row (3)
ISR(INT7_vect) {

	if(!key_interrupt_flag)
		key_interrupt_flag = 1;
		key_interrupt_row = 3;
	
}

// Scans the keypad to identify which key is pressed
// - Activate each column one by one and check row inputs
// - Return the character of the pressed key or 0 if none
char keypad_scan(void) {
	if (!key_interrupt_flag)
		return 0;

	char key = 0;
	uint8_t row = key_interrupt_row;
	_delay_ms(20); // Debounce delay

	DDRA |= 0x1F;

	for (uint8_t col = 0; col < 5; col++) {
		// Drive one column LOW at a time
		PORTA |= 0x1F;          // Set all columns HIGH
		PORTA &= ~(1 << col);   // Drive column LOW

		_delay_us(50);  // Allow signal to settle

		// Check which row is LOW
		if (!(PINE & (1 << (row + 4)))) {
			_delay_ms(20);  // Additional debounce check
			
			// Confirm row is still LOW after short delay
			if (!(PINE & (1 << (row + 4)))) {
				key = keys[row][col];  // Get key from layout

				// Wait for key to be released
				while (!(PINE & (1 << (row + 4)))) {
					_delay_ms(1);
				}
				
				break;
			}
		}
	}

	PORTA &= ~((1<<0)|(1<<1)|(1<<2)|(1<<3)|(1<<4));  // Reset all columns to LOW
	
	key_interrupt_flag = 0;
	return key;

}

// Collect keypad input to form a mathematical expression
// - Store pressed keys into buffer until '=' key is pressed
// - Handle 'C' key to clear current input
void get_keypad_input(char *buf, int bufsize) {
	int i = 0;
	char key;

	clearlcd();
	printf(">> ");

	while (i < bufsize - 1) {
		key = keypad_scan();

		if (key) {
			if (key == 'C') { // Clear input and LCD
				i = 0;
				clearlcd();
				printf(">> ");
				_delay_ms(50);
				continue;
			}
			if (key == '=') { // End input and return expression
				buf[i] = '\0';
				return;
			}

			buf[i++] = key;
			lcd_putchar(key, stdout); // Display character on LCD
		}
		_delay_ms(50);
	}

	buf[i] = '\0';
}

// Main entry point of the calculator program
// - Initialize calculator, keypad and handle user input continuously
int main(void) {
	char buf[128]; // Buffer to hold the user input expression
	//key_interrupt_flag = 0;
	initcalculator();  // Initialize LCD and standard IO redirection
	keypad_init();     // Initialize keypad GPIO and interrupts

	while (1) {
		get_keypad_input(buf, sizeof(buf)); // Get expression from keypad

		clearlcd();
		printf(">> %s", buf); // Display the entered expression on LCD

		calculate_from_buffer(buf); // Calculate and display result on LCD

		_delay_ms(20000); // Wait for user to read the result (20 sec)
		clearlcd();
	}

	return 0;
}
