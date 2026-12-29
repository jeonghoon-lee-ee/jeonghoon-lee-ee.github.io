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
	input wire [127:0] D_MEM_DI,
	output wire [127:0] D_MEM_DOUT,
	output wire [9:0] D_MEM_ADDR,//in word address
	output wire D_MEM_WEN,
	//output wire [3:0] D_MEM_BE,

	//RegFile Signals
	output wire RF_WE,
	output wire [4:0] RF_RA1,
	output wire [4:0] RF_RA2,
	output wire [4:0] RF_WA1,
	input wire [31:0] RF_RD1,
	input wire [31:0] RF_RD2,
	output wire [31:0] RF_WD,
	output wire HALT,
	output reg [31:0] NUM_INST,
	output wire [31:0] OUTPUT_PORT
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

    `define BR_JAL 2'b01
    `define BR_JALR 2'b10
    `define BR_COND 2'b11

    // Pipeline registers
    reg [128:0] IF_ID;
    reg [260:0] ID_EX;
    reg [146:0] EX_MEM;
    reg [137:0] MEM_WB;

    // Direct-mapped blocking data cache
    `define CACHE_LINES 8
    `define CACHE_INDEX_BITS 3
    `define CACHE_TAG_BITS 25

    reg cache_valid [0:`CACHE_LINES-1];
    reg [`CACHE_TAG_BITS-1:0] cache_tag [0:`CACHE_LINES-1];
    reg [127:0] cache_data [0:`CACHE_LINES-1];

    `define C_IDLE 0
    `define C_MEM_READ 1
    `define C_LOAD_UPDATE 2
    `define C_STORE_UPDATE 3
    `define C_MEM_WRITE 4

    reg [2:0] cache_state;
    reg [3:0] mem_count;
    reg pending_is_store;
    reg [1:0] pending_word_offset;
    reg [`CACHE_INDEX_BITS-1:0] pending_index;
    reg [`CACHE_TAG_BITS-1:0] pending_tag;
    reg [9:0] pending_line_addr;
    reg [31:0] pending_store_word;
    reg [127:0] pending_line;

    reg dmem_csn_reg;
    reg dmem_wen_reg;
    reg [9:0] dmem_addr_reg;
    reg [127:0] dmem_dout_reg;

    wire mem_stage_valid = EX_MEM[0];
    wire mem_stage_load = EX_MEM[137];
    wire mem_stage_store = (EX_MEM[140] == 0);
    wire mem_stage_req = mem_stage_valid && (mem_stage_load || mem_stage_store);
    wire [31:0] mem_stage_addr = EX_MEM[32:1];
    wire [`CACHE_INDEX_BITS-1:0] cache_index = mem_stage_addr[6:4];
    wire [`CACHE_TAG_BITS-1:0] cache_addr_tag = mem_stage_addr[31:7];
    wire [1:0] cache_word_offset = mem_stage_addr[3:2];
    wire [9:0] cache_line_addr = mem_stage_addr[13:4];
    wire cache_hit = cache_valid[cache_index] && (cache_tag[cache_index] == cache_addr_tag);

    function [31:0] cache_get_word;
        input [127:0] line;
        input [1:0] offset;
        begin
            case (offset)
                2'b00: cache_get_word = line[31:0];
                2'b01: cache_get_word = line[63:32];
                2'b10: cache_get_word = line[95:64];
                2'b11: cache_get_word = line[127:96];
                default: cache_get_word = 0;
            endcase
        end
    endfunction

    function [127:0] cache_put_word;
        input [127:0] line;
        input [1:0] offset;
        input [31:0] word;
        reg [127:0] new_line;
        begin
            new_line = line;
            case (offset)
                2'b00: new_line[31:0] = word;
                2'b01: new_line[63:32] = word;
                2'b10: new_line[95:64] = word;
                2'b11: new_line[127:96] = word;
                default: new_line = line;
            endcase
            cache_put_word = new_line;
        end
    endfunction

    wire [31:0] cache_hit_word = cache_get_word(cache_data[cache_index], cache_word_offset);
    wire [31:0] cache_miss_word = cache_get_word(pending_line, pending_word_offset);
    wire [31:0] cache_read_word = (cache_state == `C_LOAD_UPDATE) ? cache_miss_word : cache_hit_word;

    wire cache_complete = ((cache_state == `C_IDLE) && mem_stage_req && mem_stage_load && cache_hit) ||
                          (cache_state == `C_LOAD_UPDATE) ||
                          ((cache_state == `C_MEM_WRITE) && (mem_count == 1));
    wire cache_stall = mem_stage_req && !cache_complete;
    wire pipeline_advance = !cache_stall;

    // IF Stage: predict PC based on BTB, BHT
    `define BTB_IDX_BITS 6
    `define BTB_ENTRIES 64
    `define BTB_TAG_BITS 24

    reg btb_valid [0:`BTB_ENTRIES-1];
    reg [`BTB_TAG_BITS-1:0] btb_tag [0:`BTB_ENTRIES-1];
    reg [31:0] btb_target [0:`BTB_ENTRIES-1];
    reg [1:0] bht [0:`BTB_ENTRIES-1];

    reg [31:0] pc;
    wire [31:0] PC_PLUS_4 = pc + 4;

    assign I_MEM_CSN = ~RSTn;
    assign I_MEM_ADDR = pc[11:0];

    wire [`BTB_IDX_BITS-1:0] if_btb_idx = pc[`BTB_IDX_BITS+1:2];
    wire [`BTB_TAG_BITS-1:0] if_btb_tag = pc[31:`BTB_IDX_BITS+2];
    wire if_btb_hit = btb_valid[if_btb_idx] && (btb_tag[if_btb_idx] == if_btb_tag);
    wire if_pred_taken = if_btb_hit && bht[if_btb_idx][1];
    wire [31:0] if_pred_next_pc = if_pred_taken ? btb_target[if_btb_idx] : PC_PLUS_4;

    // ID Stage: ImmGen, Control signal, Bypass
    wire [6:0] opcode = IF_ID[7:1];
    wire [4:0] id_rd = IF_ID[12:8];
    wire [2:0] funct3 = IF_ID[15:13];
    wire [4:0] id_rs1 = IF_ID[20:16];
    wire [4:0] id_rs2 = IF_ID[25:21];
    assign RF_RA1 = cache_stall ? ID_EX[229:225] : id_rs1;
    assign RF_RA2 = cache_stall ? ID_EX[234:230] : id_rs2;
    wire [6:0] funct7 = IF_ID[32:26];

    function [31:0] ImmGen;
        input [31:0] inst;
        reg [6:0] op;
        begin
            op = inst[6:0];
            case (op)
                `LOAD, `JALR, `ITYPE:
                    ImmGen = {{20{inst[31]}}, inst[31:20]};
                `STORE:
                    ImmGen = {{20{inst[31]}}, inst[31:25], inst[11:7]};
                `BRANCH:
                    ImmGen = {{20{inst[31]}}, inst[7], inst[30:25], inst[11:8], 1'b0};
                `JAL:
                    ImmGen = {{12{inst[31]}}, inst[19:12], inst[20], inst[30:21], 1'b0};
                `LUI, `AUIPC:
                    ImmGen = {inst[31:12], 12'b0};
                default:
                    ImmGen = 32'b0;
            endcase
        end
    endfunction

    wire [31:0] id_imm = ImmGen(IF_ID[32:1]);

    // Control unit
    wire [1:0] Branch;
    wire MemRead;
    wire [1:0] MemtoReg;
    wire [4:0] ALUOp;
    wire MemWrite;
    wire [1:0] ALUSrc;
    wire RegWrite;
    wire [3:0] d_mem_be;

    RISCV_CONTROL riscv_control1 (
        .I_MEM_DI (I_MEM_DI),
        .opcode (opcode),
        .funct3 (funct3),
        .funct7 (funct7),
        .Branch (Branch),
        .MemRead (MemRead),
        .MemtoReg (MemtoReg),
        .ALUOp (ALUOp),
        .MemWrite (MemWrite),
        .ALUSrc (ALUSrc),
        .RegWrite (RegWrite)
        // .D_MEM_BE (d_mem_be)
    );

    // Load delay slot
    wire id_uses_rs1 = (opcode == `RTYPE) || (opcode == `RTYPE_CUSTOM) ||
                       (opcode == `ITYPE) || (opcode == `LOAD) ||
                       (opcode == `STORE) || (opcode == `BRANCH) ||
                       (opcode == `JALR);
    wire id_uses_rs2 = (opcode == `RTYPE) || (opcode == `RTYPE_CUSTOM) ||
                       (opcode == `STORE) || (opcode == `BRANCH);
    wire load_delay_stall = IF_ID[0] && ID_EX[0] && ID_EX[245] &&
                                (ID_EX[239:235] != 5'd0) &&
                                ((id_uses_rs1 && (ID_EX[239:235] == id_rs1)) ||
                                 (id_uses_rs2 && (ID_EX[239:235] == id_rs2)));
    wire stall = pipeline_advance && load_delay_stall; //cache stall prioritized


    wire [31:0] mw_fwd_data;
    wire mem_writeback;
    wire ex_writeback;
    wire [31:0] em_fwd_data;
    wire [31:0] mem_load_data;

	
    //Data Forwarding
    reg [31:0] rs1_fwd, rs2_fwd;
    always @(*) begin
        if (ex_writeback && EX_MEM[133:129] == ID_EX[229:225])
            rs1_fwd = em_fwd_data;
        else if (mem_writeback && RF_WA1 == ID_EX[229:225])
            rs1_fwd = mw_fwd_data;
        else rs1_fwd = ID_EX[160:129];
        if (ex_writeback && EX_MEM[133:129] == ID_EX[234:230])
            rs2_fwd = em_fwd_data;
        else if (mem_writeback && RF_WA1 == ID_EX[234:230])
            rs2_fwd = mw_fwd_data;
        else rs2_fwd = ID_EX[192:161];
    end

    // EX Stage: ALUOp, Branch Condition/Prediction Check, Load Extend 
    function [31:0] ALUresult;
        input [4:0] op;
        input [31:0] operand1;
        input [31:0] operand2;
        begin
            case (op)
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
        end
    endfunction

    function branch_taken;
        input [2:0] funct3_in;
        input [31:0] A;
        input [31:0] B;
        begin
            case (funct3_in)
                3'b000: branch_taken = (A == B);
                3'b001: branch_taken = (A != B);
                3'b100: branch_taken = ($signed(A) < $signed(B));
                3'b101: branch_taken = ($signed(A) >= $signed(B));
                3'b110: branch_taken = (A < B);
                3'b111: branch_taken = (A >= B);
                default: branch_taken = 1'b0;
            endcase
        end
    endfunction

    wire [31:0] operand1 = ID_EX[255] ? ID_EX[64:33] : rs1_fwd;
    wire [31:0] operand2 = ID_EX[254] ? ID_EX[224:193] : rs2_fwd;
    wire [31:0] ALU_result = ALUresult(ID_EX[252:248], operand1, operand2);

    wire is_branch = (ID_EX[244:243] == `BR_COND);
    wire is_jal = (ID_EX[244:243] == `BR_JAL);
    wire is_jalr = (ID_EX[244:243] == `BR_JALR);
    wire is_ctrl = is_branch || is_jal || is_jalr;

    wire [31:0] jalr_target = (rs1_fwd + ID_EX[224:193]) & 32'hfffffffe;
    wire branch_tkn = branch_taken(ID_EX[242:240], rs1_fwd, rs2_fwd);
    wire taken = is_jal || is_jalr || (is_branch && branch_tkn);
    wire [31:0] control_target = is_jalr ? jalr_target : ALU_result;
    wire [31:0] nextPC = taken ? control_target : ID_EX[96:65];
    wire mispredict_raw = ID_EX[0] && is_ctrl && (nextPC != ID_EX[128:97]);
    wire mispredict = pipeline_advance && mispredict_raw;

    wire [31:0] ex_out = is_branch ? {31'b0, branch_tkn} :
                         (ID_EX[253] == 1'b0) ? ALU_result :
                         (ID_EX[247:246] == 2'b10) ? ID_EX[96:65] :
                          ALU_result;

    function [31:0] load_extend;
        input [31:0] d;
        input [2:0] funct3_in;
        begin
            case (funct3_in)
                3'b000: load_extend = {{24{d[7]}},  d[7:0]};
                3'b001: load_extend = {{16{d[15]}}, d[15:0]};
                3'b010: load_extend = d;
                3'b100: load_extend = {24'b0, d[7:0]};
                3'b101: load_extend = {16'b0, d[15:0]};
                default: load_extend = d;
            endcase
        end
    endfunction

    assign em_fwd_data = EX_MEM[137] ? mem_load_data :
                             (EX_MEM[139:138] == 2'b10) ? EX_MEM[96:65] :
                              EX_MEM[32:1];
    assign ex_writeback = EX_MEM[0] && EX_MEM[141] && (EX_MEM[133:129] != 0) &&
                          (!mem_stage_req || cache_complete);
    
    // BTB/BHT EX-stage update wires, 2-bit saturation counter
    wire [`BTB_IDX_BITS-1:0] ex_btb_idx = ID_EX[40:35];
    wire [`BTB_TAG_BITS-1:0] ex_btb_tag = ID_EX[64:41];
    wire [1:0] ex_bht_old = bht[ex_btb_idx];
    wire [1:0] ex_bht_new = taken
                            ? (ex_bht_old == 2'b11 ? ex_bht_old : ex_bht_old + 2'b01)
                            : (ex_bht_old == 2'b00 ? ex_bht_old : ex_bht_old - 2'b01);

    // MEM stage: Memory Port Connection(WEN, CSN, ADDR, DOUT), Output MUX
    assign D_MEM_CSN = dmem_csn_reg;
    assign D_MEM_WEN = dmem_wen_reg;
    assign D_MEM_ADDR = dmem_addr_reg;
    assign D_MEM_DOUT = dmem_dout_reg;

    assign mem_load_data = load_extend(cache_read_word, EX_MEM[136:134]);
    wire [31:0] mem_out = EX_MEM[137] ? mem_load_data : EX_MEM[128:97];

    assign mw_fwd_data = (MEM_WB[135:134] == 2'b01) ? MEM_WB[64:33] :
                        (MEM_WB[135:134] == 2'b10) ? MEM_WB[96:65] :
                        MEM_WB[32:1];
    assign mem_writeback = MEM_WB[0] && MEM_WB[136] && (MEM_WB[133:129] != 0);

    // WB stage: Register Port Connection, Forward Data MUX
    assign RF_WE = mem_writeback;
    assign RF_WA1 = MEM_WB[133:129];
    assign RF_WD = mw_fwd_data;

    wire [31:0] RF_RA1_byp = (mem_writeback && RF_RA1 != 0 && RF_RA1 == RF_WA1) ? mw_fwd_data : RF_RD1;
    wire [31:0] RF_RA2_byp = (mem_writeback && RF_RA2 != 0 && RF_RA2 == RF_WA1) ? mw_fwd_data : RF_RD2;

    reg [31:0] output_port;
    reg halt;
    assign OUTPUT_PORT = output_port;
    assign HALT = halt;


    integer i;
    integer c;

    always @(posedge CLK) begin
        if (!RSTn) begin
            pc <= 0;
            IF_ID <= 0;
            ID_EX <= 0;
            EX_MEM <= {147{1'b0}};
            EX_MEM[140] <= 1;
            MEM_WB <= 0;
            NUM_INST <= 0;
            output_port <= 0;
            halt <= 0;

            cache_state <= `C_IDLE;
            mem_count <= 0;
            pending_is_store <= 0;
            pending_word_offset <= 0;
            pending_index <= 0;
            pending_tag <= 0;
            pending_line_addr <= 0;
            pending_store_word <= 0;
            pending_line <= 0;
            dmem_csn_reg <= 1;
            dmem_wen_reg <= 1;
            dmem_addr_reg <= 0;
            dmem_dout_reg <= 0;

            for (i = 0; i < `BTB_ENTRIES; i = i + 1) begin
                btb_valid[i] <= 0;
                btb_tag[i] <= 0;
                btb_target[i] <= 0;
                bht[i] <= 2'b01;
            end
            for (c = 0; c < `CACHE_LINES; c = c + 1) begin
                cache_valid[c] <= 0;
                cache_tag[c] <= 0;
                cache_data[c] <= 0;
            end
        end
        else if (!halt) begin
            dmem_csn_reg <= 1;
            dmem_wen_reg <= 1;

            if (MEM_WB[0]) begin
                NUM_INST <= NUM_INST + 1;
                output_port <= MEM_WB[128:97];
                if (MEM_WB[137])
                    halt <= 1;
            end

            // Cache controller
            case (cache_state)
                `C_IDLE: begin
                    if (mem_stage_req) begin
                        if (cache_hit) begin
                            if (mem_stage_store) begin
                                cache_data[cache_index] <= cache_put_word(cache_data[cache_index], cache_word_offset, EX_MEM[64:33]);
                                cache_tag[cache_index] <= cache_addr_tag;
                                cache_valid[cache_index] <= 1;
                                //Write-through
                                dmem_addr_reg <= cache_line_addr;
                                dmem_dout_reg <= cache_put_word(cache_data[cache_index], cache_word_offset, EX_MEM[64:33]);
                                dmem_wen_reg <= 0;
                                dmem_csn_reg <= 0;
                                mem_count <= 8;
                                cache_state <= `C_MEM_WRITE;
                            end
                        end
                        else begin
                            pending_is_store <= mem_stage_store;
                            pending_word_offset <= cache_word_offset;
                            pending_index <= cache_index;
                            pending_tag <= cache_addr_tag;
                            pending_line_addr <= cache_line_addr;
                            pending_store_word <= EX_MEM[64:33];
                            dmem_addr_reg <= cache_line_addr;
                            dmem_wen_reg <= 1;
                            dmem_csn_reg <= 0;
                            mem_count <= 8;
                            cache_state <= `C_MEM_READ;
                        end
                    end
                end

                `C_MEM_READ: begin
                    if (mem_count == 1) begin
                        pending_line <= D_MEM_DI;
                        cache_data[pending_index] <= D_MEM_DI;
                        cache_tag[pending_index] <= pending_tag;
                        cache_valid[pending_index] <= 1;
                        if (pending_is_store)
                            cache_state <= `C_STORE_UPDATE;
                        else
                            cache_state <= `C_LOAD_UPDATE;
                        mem_count <= 0;
                    end
                    else begin
                        mem_count <= mem_count - 1;
                    end
                end

                `C_LOAD_UPDATE: begin
                    cache_state <= `C_IDLE;
                end

                `C_STORE_UPDATE: begin
                    //Write-allocate
                    pending_line <= cache_put_word(pending_line, pending_word_offset, pending_store_word);
                    cache_data[pending_index] <= cache_put_word(pending_line, pending_word_offset, pending_store_word);
                    cache_tag[pending_index] <= pending_tag;
                    cache_valid[pending_index] <= 1;
                    //Write-through
                    dmem_addr_reg <= pending_line_addr;
                    dmem_dout_reg <= cache_put_word(pending_line, pending_word_offset, pending_store_word);
                    dmem_wen_reg <= 0;
                    dmem_csn_reg <= 0;
                    mem_count <= 8;
                    cache_state <= `C_MEM_WRITE;
                end

                `C_MEM_WRITE: begin
                    if (mem_count == 1) begin
                        cache_state <= `C_IDLE;
                        mem_count <= 0;
                    end
                    else begin
                        mem_count <= mem_count - 1;
                    end
                end

                default: begin
                    cache_state <= `C_IDLE;
                    mem_count <= 0;
                end
            endcase

            if (cache_stall) begin
                MEM_WB[0] <= 0;
                ID_EX[160:129] <= RF_RA1_byp;
                ID_EX[192:161] <= RF_RA2_byp;
            end
            else begin
                if (ID_EX[0] && is_ctrl) begin
                    btb_valid[ex_btb_idx] <= 1;
                    btb_tag[ex_btb_idx] <= ex_btb_tag;
                    btb_target[ex_btb_idx] <= control_target;
                    bht[ex_btb_idx] <= ex_bht_new;
                end

                if (mispredict) begin
                    pc <= nextPC;
                end
                else if (stall) begin
                    pc <= pc;
                end
                else begin
                    pc <= if_pred_next_pc;
                end

                // IF/ID latch
                if (mispredict) begin
                    IF_ID <= 0;
                end
                else if (stall) begin
                    IF_ID <= IF_ID;
                end
                else begin
                    IF_ID[0] <= 1;
                    IF_ID[32:1] <= I_MEM_DI;
                    IF_ID[64:33] <= pc;
                    IF_ID[96:65] <= PC_PLUS_4;
                    IF_ID[128:97] <= if_pred_next_pc;
                end

                // ID/EX latch
                if (mispredict) begin
                    ID_EX <= 0;
                    ID_EX[253] <= 1'b1;
                end
                else if (stall) begin
                    ID_EX <= 0;
                    ID_EX[253] <= 1;
                end
                else begin
                    ID_EX[0] <= IF_ID[0]; //valid
                    ID_EX[32:1] <= IF_ID[32:1]; //inst
                    ID_EX[64:33] <= IF_ID[64:33]; //pc
                    ID_EX[96:65] <= IF_ID[96:65]; //pc+4
                    ID_EX[128:97] <= IF_ID[128:97]; //predicted nextPC
                    ID_EX[160:129] <= RF_RA1_byp;
                    ID_EX[192:161] <= RF_RA2_byp;
                    ID_EX[224:193] <= id_imm;
                    ID_EX[229:225] <= id_rs1;
                    ID_EX[234:230] <= id_rs2;
                    ID_EX[239:235] <= id_rd;
                    ID_EX[242:240] <= funct3;
                    ID_EX[244:243] <= Branch;
                    ID_EX[245] <= MemRead;
                    ID_EX[247:246] <= MemtoReg;
                    ID_EX[252:248] <= ALUOp;
                    ID_EX[253] <= MemWrite;
                    ID_EX[255:254] <= ALUSrc;
                    ID_EX[256] <= RegWrite;
                    ID_EX[260:257] <= d_mem_be;
                end

                // EX/MEM latch
                EX_MEM[0] <= ID_EX[0];
                EX_MEM[32:1] <= ALU_result;
                EX_MEM[64:33] <= rs2_fwd;
                EX_MEM[96:65] <= ID_EX[96:65];
                EX_MEM[128:97] <= ex_out;
                EX_MEM[133:129] <= ID_EX[239:235];
                EX_MEM[136:134] <= ID_EX[242:240];
                EX_MEM[137] <= ID_EX[245];
                EX_MEM[139:138] <= ID_EX[247:246];
                EX_MEM[140] <= ID_EX[253];
                EX_MEM[141] <= ID_EX[256];
                EX_MEM[145:142] <= ID_EX[260:257];
                //Halt condition check
                EX_MEM[146] <= ID_EX[0] &&
                               (ID_EX[32:1] == 32'h00008067) &&
                               (jalr_target == 32'h0000000c);

                // MEM/WB latch
                MEM_WB[0] <= EX_MEM[0];
                MEM_WB[32:1] <= EX_MEM[32:1];
                MEM_WB[64:33] <= mem_load_data;
                MEM_WB[96:65] <= EX_MEM[96:65];
                MEM_WB[128:97] <= mem_out;
                MEM_WB[133:129] <= EX_MEM[133:129];
                MEM_WB[135:134] <= EX_MEM[139:138];
                MEM_WB[136] <= EX_MEM[141];
                MEM_WB[137] <= EX_MEM[0] && EX_MEM[146];
            end
        end
    end

endmodule
