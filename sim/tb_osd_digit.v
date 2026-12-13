`timescale 1ns/1ns

module tb_osd_digit;
  reg [3:0] value = 0;
  reg [4:0] col = 0;
  reg [4:0] row = 0;
  wire on;

  osd_digit dut (.value(value), .col(col), .row(row), .on(on));

  function [34:0] ref_font(input [3:0] v);
    begin
      case (v)
        4'd0: ref_font = {5'h0E, 5'h11, 5'h11, 5'h11, 5'h11, 5'h11, 5'h0E};
        4'd1: ref_font = {5'h04, 5'h0C, 5'h04, 5'h04, 5'h04, 5'h04, 5'h0E};
        4'd2: ref_font = {5'h0E, 5'h11, 5'h01, 5'h02, 5'h04, 5'h08, 5'h1F};
        4'd3: ref_font = {5'h1F, 5'h02, 5'h04, 5'h02, 5'h01, 5'h11, 5'h0E};
        4'd4: ref_font = {5'h02, 5'h06, 5'h0A, 5'h12, 5'h1F, 5'h02, 5'h02};
        4'd5: ref_font = {5'h1F, 5'h10, 5'h1E, 5'h01, 5'h01, 5'h11, 5'h0E};
        4'd6: ref_font = {5'h0E, 5'h11, 5'h10, 5'h1E, 5'h11, 5'h11, 5'h0E};
        4'd7: ref_font = {5'h1F, 5'h01, 5'h02, 5'h04, 5'h08, 5'h08, 5'h08};
        4'd8: ref_font = {5'h0E, 5'h11, 5'h11, 5'h0E, 5'h11, 5'h11, 5'h0E};
        4'd9: ref_font = {5'h0E, 5'h11, 5'h11, 5'h0F, 5'h01, 5'h01, 5'h0E};
        4'd10: ref_font = {5'h1E, 5'h11, 5'h11, 5'h1E, 5'h10, 5'h10, 5'h10};
        default: ref_font = 35'd0;
      endcase
    end
  endfunction

  integer v, r, c, errors = 0, total = 0;
  reg [34:0] pat;
  reg exp_on;

  initial begin
    for (v = 0; v < 16; v = v + 1) begin
      value = v[3:0];
      pat = ref_font(value);
      for (r = 0; r < 28; r = r + 1) begin
        row = r[4:0];
        for (c = 0; c < 20; c = c + 1) begin
          col = c[4:0];
          #1;
          exp_on = pat[(6 - (r / 4)) * 5 + (4 - (c / 4))];
          if (on !== exp_on) begin
            $display("FAIL: v=%0d r=%0d c=%0d on=%b != exp=%b", v, r, c, on, exp_on);
            errors = errors + 1;
          end
          total = total + 1;
        end
      end
    end

    if (errors == 0) begin
      $display("PASS: tb_osd_digit (%0d pixels across 16 values verified)", total);
      $finish;
    end else begin
      $display("FAIL: tb_osd_digit errors=%0d", errors);
      $fatal(1);
    end
  end
endmodule
