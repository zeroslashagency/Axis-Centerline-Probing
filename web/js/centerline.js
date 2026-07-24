/*
 * centerline.js — browser/node port of centerline.py
 *
 * Two models for 5-axis rotary-axis centerline (center of rotation):
 *   VMXFieldCalc     — simplified B-axis field tool (difference-and-halve)
 *   BCCenterlineCalc — full B + C model
 *
 * All lengths in mm. Every formula is linear, so sensitivity gains are exact
 * constants. Validated to reproduce the source spreadsheets' cached values.
 *
 * Dual export: attaches to window.Centerline in a browser, module.exports in node.
 */
(function (global) {
  "use strict";

  var VMX_DEFAULTS = {
    // setup / calibration block
    master_ref_tool_len: 127.00508,
    ref_tool_radius: 6.35635,          // present in sheet but unused by any formula
    compression_gauge: 50.0,
    master_ref_tool_z_calc: -322.72,
    ind_zcal_to_gauge: -325.012,
    gauge_block_under_ind: 0.0,
    sphere_radius: 12.7,
    // field-measurement block
    z_at_bneg90_to_gauge: -482.27,
    gauge_block_h_neg: 152.4,
    z_at_bpos90_to_gauge: -582.303,
    gauge_block_h_pos: 152.4,
    x_at_bneg90_to_sphere: 188.124,
    x_at_bpos90_to_sphere: 1045.56
  };

  function VMXFieldCalc(overrides) {
    var p = Object.assign({}, VMX_DEFAULTS, overrides || {});
    Object.assign(this, p);
  }
  VMXFieldCalc.DEFAULTS = VMX_DEFAULTS;
  VMXFieldCalc.INPUT_KEYS = Object.keys(VMX_DEFAULTS);

  Object.defineProperties(VMXFieldCalc.prototype, {
    E4: { get: function () { return this.ind_zcal_to_gauge - this.gauge_block_under_ind; } },
    B6: { get: function () { return this.master_ref_tool_z_calc - this.compression_gauge; } },
    B7: { get: function () { return this.B6 - this.master_ref_tool_len; } },
    E5: { get: function () { return this.E4 - this.B7; } },
    B14: { get: function () { return this.z_at_bneg90_to_gauge - this.gauge_block_h_neg; } },
    B18: { get: function () { return this.z_at_bpos90_to_gauge - this.gauge_block_h_pos; } },
    b_centerline_x: { get: function () { return (this.B14 - this.B18) / 2.0; } },
    b_centerline_z: {
      get: function () {
        return (this.x_at_bpos90_to_sphere - this.x_at_bneg90_to_sphere) / 2.0
          - this.E5 - this.sphere_radius;
      }
    }
  });

  VMXFieldCalc.prototype.results = function () {
    return {
      B_centerline_X: this.b_centerline_x,
      B_centerline_Z: this.b_centerline_z,
      E4: this.E4, B6: this.B6, B7: this.B7, E5: this.E5,
      B14: this.B14, B18: this.B18
    };
  };

  // Exact linear gains d(output)/d(input).
  VMXFieldCalc.gains = function () {
    return {
      B_centerline_X: {
        z_at_bneg90_to_gauge: +0.5,
        gauge_block_h_neg: -0.5,
        z_at_bpos90_to_gauge: -0.5,
        gauge_block_h_pos: +0.5
      },
      B_centerline_Z: {
        x_at_bpos90_to_sphere: +0.5,
        x_at_bneg90_to_sphere: -0.5,
        ind_zcal_to_gauge: -1.0,       // E2
        gauge_block_under_ind: +1.0,   // E3
        master_ref_tool_z_calc: +1.0,  // B5 (through B6)
        compression_gauge: -1.0,       // B4 (through B6)
        master_ref_tool_len: -1.0,     // B2 (through B7)
        sphere_radius: -1.0            // E6
      }
    };
  };

  var BC_DEFAULTS = {
    sphere_radius: 12.7,        // C72
    master_ref_tool_len: 127.0, // C73
    tool_setter_height: 50.022, // C75
    ref_tool_machine_z: -322.34,// C104
    ind_abs_tool_len: 239.71,   // C145
    ind_machine_z_top: -30.13,  // C146
    b0c0_x: 574.359,   // C180
    b0c0_y: 328.757,   // C181
    b0c0_z: -120.185,  // C182
    ind_tool_len: 156.283,  // C192
    bneg90_x: 120.101,   // C224
    bneg90_y: 328.785,   // C225
    bneg90_z: -474.627,  // C226
    c180_x: 882.503,   // C273
    c180_y: 283.17,    // C274
    c180_z: -120.181   // C275
  };

  function BCCenterlineCalc(overrides) {
    var p = Object.assign({}, BC_DEFAULTS, overrides || {});
    Object.assign(this, p);
  }
  BCCenterlineCalc.DEFAULTS = BC_DEFAULTS;
  BCCenterlineCalc.INPUT_KEYS = Object.keys(BC_DEFAULTS);

  Object.defineProperties(BCCenterlineCalc.prototype, {
    part_kinematics_z: {
      get: function () { return this.ref_tool_machine_z - this.master_ref_tool_len - this.tool_setter_height; }
    },
    sphere_centre_z: {
      get: function () { return this.ind_machine_z_top - this.ind_abs_tool_len - this.sphere_radius; }
    },
    height_on_sphere: {
      get: function () { return this.b0c0_z - this.sphere_centre_z - this.ind_tool_len; }
    },
    a_segment: {
      get: function () { return 0.5 * ((this.b0c0_z - this.bneg90_z) + (this.b0c0_x - this.bneg90_x)); }
    },
    b_segment: {
      get: function () { return (this.b0c0_x - this.bneg90_x) - this.a_segment; }
    },
    b_centerline_x: { get: function () { return this.b_segment; } },
    b_centerline_z: { get: function () { return this.a_segment - this.ind_tool_len - this.height_on_sphere; } },
    c_centerline_x: { get: function () { return (this.b0c0_x + this.c180_x) / 2.0; } },
    c_centerline_y: { get: function () { return (this.b0c0_y + this.c180_y) / 2.0; } }
  });

  BCCenterlineCalc.prototype.results = function () {
    return {
      B_centerline_X: this.b_centerline_x,
      B_centerline_Z: this.b_centerline_z,
      C_centerline_X: this.c_centerline_x,
      C_centerline_Y: this.c_centerline_y,
      PartKinematics_Z: this.part_kinematics_z,
      SphereCentre_Z: this.sphere_centre_z,
      HeightOnSphere_100: this.height_on_sphere
    };
  };

  var API = { VMXFieldCalc: VMXFieldCalc, BCCenterlineCalc: BCCenterlineCalc };
  if (typeof module !== "undefined" && module.exports) module.exports = API;
  else global.Centerline = API;
})(typeof window !== "undefined" ? window : globalThis);
