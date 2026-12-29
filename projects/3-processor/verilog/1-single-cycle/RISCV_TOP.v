module RISCV_TOP (
	//General Signals
	input wire CLK,
	input wire RSTn,

	//I-Memory Signals
	output wire I_MEM_CSN,
	input wire [31:0] I_MEM_DI,//input from IM
	output reg [11:0] I_MEM_ADDR,//in byte address

	//D-Memory Signals
	output wire D_MEM_CSN,
	input wire [31:0] D_MEM_DI,
	output wire [31:0] D_MEM_DOUT,
	output wire [11:0] D_MEM_ADDR,//in word address
	output wire D_MEM_WEN,
	output wire [3:0] D_MEM_BE,

	//RegFile Signals
	output wire RF_WE,
	output wire [4:0] RF_RA1,
	output wire [4:0] RF_RA2,
	output wire [4:0] RF_WA1,
	input wire [31:0] RF_RD1,
	input wire [31:0] RF_RD2,
	output wire [31:0] RF_WD,
	output wire HALT,                   // if set, terminate program
	output reg [31:0] NUM_INST,         // number of instruction completed
	output wire [31:0] OUTPUT_PORT      // equal RF_WD this port is used for test
	);

	assign OUTPUT_PORT = RF_WD;

	initial begin
		NUM_INST <= 0;
	end

	// Only allow for NUM_INST
	always @ (negedge CLK) begin
		if (RSTn) NUM_INST <= NUM_INST + 1;
	end


    reg [31:0] PC;
    wire [31:0] nextPC;
    wire [31:0] PC_PLUS_4;

	reg halt;
	reg [31:0] d_mem_dout;
	reg branch_taken;
	reg [31:0] operand1, operand2, ALUresult;
    wire [31:0] branch_target;
    wire [31:0] jal_target;
    wire [31:0] jalr_target;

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

    wire [6:0] opcode;
    wire [2:0] funct3;
	wire [6:0] funct7;

	wire [1:0] Branch;
	wire MemRead;
	wire [1:0] MemtoReg;
	wire [4:0] ALUOp;
	wire MemWrite;
	wire [1:0] ALUSrc;
	wire RegWrite;

    assign I_MEM_CSN = ~RSTn;
	assign D_MEM_CSN = ~RSTn;
    assign PC_PLUS_4 = PC + 4;

	assign opcode = I_MEM_DI[6:0];
    assign RF_WA1 = I_MEM_DI[11:7];
    assign funct3 = I_MEM_DI[14:12];
    assign RF_RA1 = I_MEM_DI[19:15];
    assign RF_RA2 = I_MEM_DI[24:20];
    assign funct7 = I_MEM_DI[31:25];

	RISCV_CONTROL riscv_control1(
		//input
		.I_MEM_DI (I_MEM_DI),
		.opcode	(opcode),
		.funct3	(funct3),
		.funct7	(funct7),

		//output
		.Branch	(Branch),
		.MemRead (MemRead),
		.MemtoReg (MemtoReg),
		.ALUOp (ALUOp),
		.MemWrite (D_MEM_WEN),
		.ALUSrc (ALUSrc),
		.RegWrite (RF_WE),
		.D_MEM_BE (D_MEM_BE)

	);

	assign nextPC = ~RSTn ? 32'b0 :
	    (Branch == 2'b01) ? jal_target :
	    (Branch == 2'b10) ? (jalr_target & 32'hFFFFFFFE) :
	    (Branch == 2'b11) ? (branch_taken ? branch_target : PC_PLUS_4) :
	                        PC_PLUS_4;

	//////////////////////IF///////////////////////

	initial PC <= 0;

    always @ (posedge CLK) begin
        PC <= nextPC;
        I_MEM_ADDR <= nextPC & 12'hFFF;
    end

    assign HALT = ((RF_RD1==32'h0000000c) && (I_MEM_DI == 32'h00008067))? 1 : 0 ;
	

	//////////////////////IF///////////////////////


	//////////////////////ID///////////////////////

	reg [31:0] ImmGen;

	always @(*) begin
		case (opcode)
			`LOAD, `JALR, `ITYPE:
				ImmGen = {{20{I_MEM_DI[31]}}, I_MEM_DI[31:20]};
			`STORE:
				ImmGen = {{20{I_MEM_DI[31]}}, I_MEM_DI[31:25], I_MEM_DI[11:7]};
			`BRANCH:
				ImmGen = {{20{I_MEM_DI[31]}}, I_MEM_DI[7], I_MEM_DI[30:25], I_MEM_DI[11:8], 1'b0};
			`JAL:
				ImmGen = {{12{I_MEM_DI[31]}}, I_MEM_DI[19:12], I_MEM_DI[20], I_MEM_DI[30:21], 1'b0};
			`LUI, `AUIPC:
				ImmGen = {I_MEM_DI[31:12], 12'b0};
			default: ImmGen = 32'b0;
		endcase
    end

	//////////////////////ID///////////////////////


	//////////////////////EX///////////////////////

    assign branch_target = PC + ImmGen;
    assign jal_target = PC + ImmGen;
    assign jalr_target = (RF_RD1 + ImmGen) & 32'hFFFFFFFE;

	always @(*) begin
		// Operand mux
		operand1 = ALUSrc[1] ? PC : RF_RD1;
		operand2 = ALUSrc[0] ? ImmGen : RF_RD2;

		//ALU
		case (ALUOp)
			5'b00000: ALUresult = operand1 + operand2; // ADD
			5'b10000: ALUresult = operand1 - operand2; // SUB
			5'b00001: ALUresult = operand1 << operand2; // SLL
			5'b00010: ALUresult = $signed(operand1) < $signed(operand2); // SLT
			5'b00011: ALUresult = operand1 < operand2; // SLTU
			5'b00100: ALUresult = operand1 ^ operand2; // XOR
			5'b00101: ALUresult = operand1 >> operand2; // SRL
			5'b10101: ALUresult = operand1 >>> operand2; // SRA
			5'b00110: ALUresult = operand1 | operand2;  // OR
			5'b00111: ALUresult = operand1 & operand2; // AND
			5'b01000: ALUresult = operand1 * operand2; // MULT
			5'b01001: ALUresult = operand1 % operand2; // MOD
			5'b01010: ALUresult = !(operand1%2); // ISEVEN
			5'b11000: ALUresult = operand2; // LUI
			default:  ALUresult = 32'b0;
		endcase

        if (opcode == `BRANCH) begin
            case (funct3)
                3'b000: branch_taken = (RF_RD1 == RF_RD2);
                3'b001: branch_taken = (RF_RD1 != RF_RD2);
                3'b100: branch_taken = ($signed(RF_RD1) < $signed(RF_RD2));
                3'b101: branch_taken = ($signed(RF_RD1) >= $signed(RF_RD2));
                3'b110: branch_taken = (RF_RD1 < RF_RD2);
                3'b111: branch_taken = (RF_RD1 >= RF_RD2);
                default: branch_taken = 1'b0;
            endcase
            ALUresult = {31'b0, branch_taken};
        end

    end

	//////////////////////EX///////////////////////


	//////////////////////MEM///////////////////////
	
	assign D_MEM_ADDR = ALUresult & 16'h3FFF;
	assign D_MEM_DOUT = RF_RD2;

	always @(*) begin
        if(MemRead) begin
            case (funct3)
                3'b000: d_mem_dout = {{24{D_MEM_DI[7]}}, D_MEM_DI[7:0]}; // LB
                3'b001: d_mem_dout = {{16{D_MEM_DI[15]}}, D_MEM_DI[15:0]}; // LH
                3'b010: d_mem_dout = D_MEM_DI; // LW
                3'b100: d_mem_dout = {24'b0, D_MEM_DI[7:0]}; // LBU
                3'b101: d_mem_dout = {16'b0, D_MEM_DI[15:0]}; // LHU
                default: d_mem_dout = D_MEM_DI;
            endcase
        end
    end

	//////////////////////MEM///////////////////////


	//////////////////////WB///////////////////////

	reg [31:0] rf_wd;
	assign RF_WD = rf_wd;
	
	always @(*) begin
		case (MemtoReg)
			2'b00: rf_wd = ALUresult;
			2'b01: rf_wd = d_mem_dout;
			2'b10: rf_wd = PC_PLUS_4;
			default: rf_wd = 32'b0;
		endcase
    end

	//////////////////////WB///////////////////////


endmodule
