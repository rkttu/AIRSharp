// IL code: module
.class private auto ansi '<Module>'
{
} // end of class <Module>

.class public auto ansi abstract sealed AIRSharp.Generated.AirExports
	extends [System.Private.CoreLib]System.Object
{
	// Methods
	.method public hidebysig static
		int32 OrderTotal (
			int32 '',
			bool '',
			bool ''
		) cil managed
	{
		// Method begins at RVA 0x2050
		// Header size: 12
		// Code size: 401 (0x191)
		.maxstack 4

		IL_0000: ldc.i4 0
		IL_0005: ldarg 0
		IL_0009: clt
		IL_000b: brfalse IL_018b

		IL_0010: ldarg 0
		IL_0014: ldarg 0
		IL_0018: ldc.i4 100000
		IL_001d: clt
		IL_001f: brfalse IL_005b

		IL_0024: ldarg 1
		IL_0028: brfalse IL_0051

		IL_002d: ldarg 0
		IL_0031: ldc.i4 60000
		IL_0036: clt
		IL_0038: brfalse IL_0047

		IL_003d: ldc.i4 0
		IL_0042: br IL_004c

		IL_0047: ldc.i4 6000

		IL_004c: br IL_0056

		IL_0051: ldc.i4 0

		IL_0056: br IL_0073

		IL_005b: ldarg 1
		IL_005f: brfalse IL_006e

		IL_0064: ldc.i4 12000
		IL_0069: br IL_0073

		IL_006e: ldc.i4 4000

		IL_0073: sub.ovf
		IL_0074: ldarg 2
		IL_0078: brfalse IL_00a3

		IL_007d: ldarg 1
		IL_0081: brfalse IL_0090

		IL_0086: ldc.i4 100000
		IL_008b: br IL_0095

		IL_0090: ldc.i4 75000

		IL_0095: ldarg 0
		IL_0099: cgt
		IL_009b: ldc.i4.0
		IL_009c: ceq
		IL_009e: br IL_00a8

		IL_00a3: ldc.i4 0

		IL_00a8: brfalse IL_00b7

		IL_00ad: ldc.i4 3000
		IL_00b2: br IL_00bc

		IL_00b7: ldc.i4 0

		IL_00bc: sub.ovf
		IL_00bd: ldarg 0
		IL_00c1: ldarg 0
		IL_00c5: ldc.i4 100000
		IL_00ca: clt
		IL_00cc: brfalse IL_0108

		IL_00d1: ldarg 1
		IL_00d5: brfalse IL_00fe

		IL_00da: ldarg 0
		IL_00de: ldc.i4 60000
		IL_00e3: clt
		IL_00e5: brfalse IL_00f4

		IL_00ea: ldc.i4 0
		IL_00ef: br IL_00f9

		IL_00f4: ldc.i4 6000

		IL_00f9: br IL_0103

		IL_00fe: ldc.i4 0

		IL_0103: br IL_0120

		IL_0108: ldarg 1
		IL_010c: brfalse IL_011b

		IL_0111: ldc.i4 12000
		IL_0116: br IL_0120

		IL_011b: ldc.i4 4000

		IL_0120: sub.ovf
		IL_0121: ldarg 2
		IL_0125: brfalse IL_0150

		IL_012a: ldarg 1
		IL_012e: brfalse IL_013d

		IL_0133: ldc.i4 100000
		IL_0138: br IL_0142

		IL_013d: ldc.i4 75000

		IL_0142: ldarg 0
		IL_0146: cgt
		IL_0148: ldc.i4.0
		IL_0149: ceq
		IL_014b: br IL_0155

		IL_0150: ldc.i4 0

		IL_0155: brfalse IL_0164

		IL_015a: ldc.i4 3000
		IL_015f: br IL_0169

		IL_0164: ldc.i4 0

		IL_0169: sub.ovf
		IL_016a: ldc.i4 55000
		IL_016f: clt
		IL_0171: brfalse IL_0180

		IL_0176: ldc.i4 2500
		IL_017b: br IL_0185

		IL_0180: ldc.i4 0

		IL_0185: add.ovf
		IL_0186: br IL_0190

		IL_018b: ldc.i4 0

		IL_0190: ret
	} // end of method AirExports::OrderTotal

} // end of class AIRSharp.Generated.AirExports
