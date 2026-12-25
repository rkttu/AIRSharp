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
		// Code size: 447 (0x1bf)
		.maxstack 4

		IL_0000: ldc.i4 0
		IL_0005: ldarg 0
		IL_0009: clt
		IL_000b: brfalse IL_01b9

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
		IL_0078: brfalse IL_00ce

		IL_007d: ldarg 1
		IL_0081: brfalse IL_00aa

		IL_0086: ldarg 0
		IL_008a: ldc.i4 100000
		IL_008f: clt
		IL_0091: brfalse IL_00a0

		IL_0096: ldc.i4 0
		IL_009b: br IL_00a5

		IL_00a0: ldc.i4 3000

		IL_00a5: br IL_00c9

		IL_00aa: ldarg 0
		IL_00ae: ldc.i4 75000
		IL_00b3: clt
		IL_00b5: brfalse IL_00c4

		IL_00ba: ldc.i4 0
		IL_00bf: br IL_00c9

		IL_00c4: ldc.i4 3000

		IL_00c9: br IL_00d3

		IL_00ce: ldc.i4 0

		IL_00d3: sub.ovf
		IL_00d4: ldarg 0
		IL_00d8: ldarg 0
		IL_00dc: ldc.i4 100000
		IL_00e1: clt
		IL_00e3: brfalse IL_011f

		IL_00e8: ldarg 1
		IL_00ec: brfalse IL_0115

		IL_00f1: ldarg 0
		IL_00f5: ldc.i4 60000
		IL_00fa: clt
		IL_00fc: brfalse IL_010b

		IL_0101: ldc.i4 0
		IL_0106: br IL_0110

		IL_010b: ldc.i4 6000

		IL_0110: br IL_011a

		IL_0115: ldc.i4 0

		IL_011a: br IL_0137

		IL_011f: ldarg 1
		IL_0123: brfalse IL_0132

		IL_0128: ldc.i4 12000
		IL_012d: br IL_0137

		IL_0132: ldc.i4 4000

		IL_0137: sub.ovf
		IL_0138: ldarg 2
		IL_013c: brfalse IL_0192

		IL_0141: ldarg 1
		IL_0145: brfalse IL_016e

		IL_014a: ldarg 0
		IL_014e: ldc.i4 100000
		IL_0153: clt
		IL_0155: brfalse IL_0164

		IL_015a: ldc.i4 0
		IL_015f: br IL_0169

		IL_0164: ldc.i4 3000

		IL_0169: br IL_018d

		IL_016e: ldarg 0
		IL_0172: ldc.i4 75000
		IL_0177: clt
		IL_0179: brfalse IL_0188

		IL_017e: ldc.i4 0
		IL_0183: br IL_018d

		IL_0188: ldc.i4 3000

		IL_018d: br IL_0197

		IL_0192: ldc.i4 0

		IL_0197: sub.ovf
		IL_0198: ldc.i4 55000
		IL_019d: clt
		IL_019f: brfalse IL_01ae

		IL_01a4: ldc.i4 2500
		IL_01a9: br IL_01b3

		IL_01ae: ldc.i4 0

		IL_01b3: add.ovf
		IL_01b4: br IL_01be

		IL_01b9: ldc.i4 0

		IL_01be: ret
	} // end of method AirExports::OrderTotal

} // end of class AIRSharp.Generated.AirExports
