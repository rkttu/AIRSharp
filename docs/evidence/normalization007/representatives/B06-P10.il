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
		.maxstack 5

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

		IL_007d: ldarg 0
		IL_0081: ldc.i4 75000
		IL_0086: clt
		IL_0088: brfalse IL_0097

		IL_008d: ldc.i4 0
		IL_0092: br IL_00c9

		IL_0097: ldarg 1
		IL_009b: brfalse IL_00c4

		IL_00a0: ldarg 0
		IL_00a4: ldc.i4 100000
		IL_00a9: clt
		IL_00ab: brfalse IL_00ba

		IL_00b0: ldc.i4 0
		IL_00b5: br IL_00bf

		IL_00ba: ldc.i4 3000

		IL_00bf: br IL_00c9

		IL_00c4: ldc.i4 3000

		IL_00c9: br IL_00d3

		IL_00ce: ldc.i4 0

		IL_00d3: sub.ovf
		IL_00d4: ldc.i4 55000
		IL_00d9: ldarg 0
		IL_00dd: ldarg 0
		IL_00e1: ldc.i4 100000
		IL_00e6: clt
		IL_00e8: brfalse IL_0124

		IL_00ed: ldarg 1
		IL_00f1: brfalse IL_011a

		IL_00f6: ldarg 0
		IL_00fa: ldc.i4 60000
		IL_00ff: clt
		IL_0101: brfalse IL_0110

		IL_0106: ldc.i4 0
		IL_010b: br IL_0115

		IL_0110: ldc.i4 6000

		IL_0115: br IL_011f

		IL_011a: ldc.i4 0

		IL_011f: br IL_013c

		IL_0124: ldarg 1
		IL_0128: brfalse IL_0137

		IL_012d: ldc.i4 12000
		IL_0132: br IL_013c

		IL_0137: ldc.i4 4000

		IL_013c: sub.ovf
		IL_013d: ldarg 2
		IL_0141: brfalse IL_0197

		IL_0146: ldarg 0
		IL_014a: ldc.i4 75000
		IL_014f: clt
		IL_0151: brfalse IL_0160

		IL_0156: ldc.i4 0
		IL_015b: br IL_0192

		IL_0160: ldarg 1
		IL_0164: brfalse IL_018d

		IL_0169: ldarg 0
		IL_016d: ldc.i4 100000
		IL_0172: clt
		IL_0174: brfalse IL_0183

		IL_0179: ldc.i4 0
		IL_017e: br IL_0188

		IL_0183: ldc.i4 3000

		IL_0188: br IL_0192

		IL_018d: ldc.i4 3000

		IL_0192: br IL_019c

		IL_0197: ldc.i4 0

		IL_019c: sub.ovf
		IL_019d: cgt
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
