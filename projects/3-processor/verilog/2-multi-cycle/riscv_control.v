module RISCV_CONTROL (
	input wire [31:0] I_MEM_DI,
	input wire [6:0] opcode,
	input wire [2:0] funct3,
	input wire [6:0] funct7,
	input wire [2:0] state,

	output reg [1:0] Branch,
	output reg MemRead,
	output reg [1:0] MemtoReg,
	output reg [4:0] ALUOp,
	output reg MemWrite,
	output reg [1:0] ALUSrc,
	output reg RegWrite,
	output reg [3:0] D_MEM_BE
	);

	`define LUI 7'b0110111
	`define AUIPC 7'b0010111
	`define JAL 7'b1101111
	`define JALR 7'b1100111
	`define BRANCH 7'b1100011
	`define LOAD 7'b0000011
	`define STORE 7'b0100011
	`define ITYPE 7'b0010011
	`define RTYPE 7'b0110011
	`define RTYPE_CUSTOM 7'b0001011

    `define IF 3'b000
    `define ID 3'b001
    `define EX 3'b010
    `define MEM 3'b011
    `define WB 3'b100


	always @(*) begin
		//Defaults
		Branch = 2'b00;
		MemRead = 0;
		MemtoReg = 2'b00;
		ALUOp = {funct7[5], funct7[0], funct3};
		MemWrite = 1;
		ALUSrc = 2'b01;
		RegWrite = 1;
		D_MEM_BE = 4'b0000;

		//ByteEnable
		if (state == `MEM) begin
			if ((opcode == `LOAD) || (opcode == `STORE)) begin
				case (funct3[1:0])
					2'b00: D_MEM_BE = 4'b0001;
					2'b01: D_MEM_BE = 4'b0011;
					2'b10: D_MEM_BE = 4'b1111;
					default: D_MEM_BE = 4'b0000;
				endcase
			end
		end


		case (opcode)

			`ITYPE: begin
				case (funct3)
					3'b001: ALUOp = {1'b0, 1'b0, funct3};
					3'b101: ALUOp = {funct7[5], 1'b0, funct3};
					default: ALUOp = {1'b0, 1'b0, funct3};
				endcase
			end

			`RTYPE: begin
				ALUSrc = 2'b00;
				ALUOp = {funct7[5], funct7[0], funct3};
			end

            `RTYPE_CUSTOM: begin
                ALUSrc = 2'b00;
				case ({funct7, funct3})
                    {7'b0000000, 3'b111}: ALUOp = 5'b01000;
                    {7'b0000001, 3'b111}: ALUOp = 5'b01001;
                    {7'b0000010, 3'b110}: ALUOp = 5'b01010;
                    default: ALUOp = 5'b00000;
                endcase
            end

			`LOAD: begin
				MemRead = 1;
				MemtoReg = 2'b01;
				ALUOp = 5'b00000;
			end

			`STORE: begin
				RegWrite = 0;
				MemWrite = 0;
				ALUOp = 5'b00000;
			end

			`BRANCH: begin
				RegWrite = 0;
				Branch = 2'b11;
				ALUSrc = 2'b11;
				ALUOp = 5'b00000;
			end

			`JAL: begin
				Branch = 2'b01;
				ALUSrc = 2'b11;
				MemtoReg = 2'b10;
				ALUOp = 5'b00000;
			end

			`JALR: begin
				Branch = 2'b10;
				ALUSrc = 2'b01;
				MemtoReg = 2'b10;
				ALUOp = 5'b00000;
			end

			`LUI: begin
				ALUSrc = 2'b01;
				ALUOp = 5'b11000;
			end

			`AUIPC: begin
				ALUSrc = 2'b11;
				ALUOp = 5'b00000;
			end

		endcase
	end

endmodule
