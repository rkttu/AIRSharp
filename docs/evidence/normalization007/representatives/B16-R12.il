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
		.maxstack 5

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
		IL_00bd: ldc.i4 55000
		IL_00c2: ldarg 0
		IL_00c6: ldarg 0
		IL_00ca: ldc.i4 100000
		IL_00cf: clt
		IL_00d1: brfalse IL_010d

		IL_00d6: ldarg 1
		IL_00da: brfalse IL_0103

		IL_00df: ldarg 0
		IL_00e3: ldc.i4 60000
		IL_00e8: clt
		IL_00ea: brfalse IL_00f9

		IL_00ef: ldc.i4 0
		IL_00f4: br IL_00fe

		IL_00f9: ldc.i4 6000

		IL_00fe: br IL_0108

		IL_0103: ldc.i4 0

		IL_0108: br IL_0125

		IL_010d: ldarg 1
		IL_0111: brfalse IL_0120

		IL_0116: ldc.i4 12000
		IL_011b: br IL_0125

		IL_0120: ldc.i4 4000

		IL_0125: sub.ovf
		IL_0126: ldarg 2
		IL_012a: brfalse IL_0155

		IL_012f: ldarg 1
		IL_0133: brfalse IL_0142

		IL_0138: ldc.i4 100000
		IL_013d: br IL_0147

		IL_0142: ldc.i4 75000

		IL_0147: ldarg 0
		IL_014b: cgt
		IL_014d: ldc.i4.0
		IL_014e: ceq
		IL_0150: br IL_015a

		IL_0155: ldc.i4 0

		IL_015a: brfalse IL_0169

		IL_015f: ldc.i4 3000
		IL_0164: br IL_016e

		IL_0169: ldc.i4 0

		IL_016e: sub.ovf
		IL_016f: cgt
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
