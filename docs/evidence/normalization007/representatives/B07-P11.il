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
		// Code size: 560 (0x230)
		.maxstack 3

		IL_0000: ldc.i4 0
		IL_0005: ldarg 0
		IL_0009: clt
		IL_000b: brfalse IL_022a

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
		IL_0078: brfalse IL_00b4

		IL_007d: ldarg 1
		IL_0081: brfalse IL_0090

		IL_0086: ldc.i4 100000
		IL_008b: br IL_0095

		IL_0090: ldc.i4 75000

		IL_0095: ldarg 0
		IL_0099: cgt
		IL_009b: brfalse IL_00aa

		IL_00a0: ldc.i4 0
		IL_00a5: br IL_00af

		IL_00aa: ldc.i4 3000

		IL_00af: br IL_00b9

		IL_00b4: ldc.i4 0

		IL_00b9: sub.ovf
		IL_00ba: ldc.i4 55000
		IL_00bf: clt
		IL_00c1: brfalse IL_017b

		IL_00c6: ldarg 0
		IL_00ca: ldarg 0
		IL_00ce: ldc.i4 100000
		IL_00d3: clt
		IL_00d5: brfalse IL_0111

		IL_00da: ldarg 1
		IL_00de: brfalse IL_0107

		IL_00e3: ldarg 0
		IL_00e7: ldc.i4 60000
		IL_00ec: clt
		IL_00ee: brfalse IL_00fd

		IL_00f3: ldc.i4 0
		IL_00f8: br IL_0102

		IL_00fd: ldc.i4 6000

		IL_0102: br IL_010c

		IL_0107: ldc.i4 0

		IL_010c: br IL_0129

		IL_0111: ldarg 1
		IL_0115: brfalse IL_0124

		IL_011a: ldc.i4 12000
		IL_011f: br IL_0129

		IL_0124: ldc.i4 4000

		IL_0129: sub.ovf
		IL_012a: ldarg 2
		IL_012e: brfalse IL_016a

		IL_0133: ldarg 1
		IL_0137: brfalse IL_0146

		IL_013c: ldc.i4 100000
		IL_0141: br IL_014b

		IL_0146: ldc.i4 75000

		IL_014b: ldarg 0
		IL_014f: cgt
		IL_0151: brfalse IL_0160

		IL_0156: ldc.i4 0
		IL_015b: br IL_0165

		IL_0160: ldc.i4 3000

		IL_0165: br IL_016f

		IL_016a: ldc.i4 0

		IL_016f: sub.ovf
		IL_0170: ldc.i4 2500
		IL_0175: add.ovf
		IL_0176: br IL_0225

		IL_017b: ldarg 0
		IL_017f: ldarg 0
		IL_0183: ldc.i4 100000
		IL_0188: clt
		IL_018a: brfalse IL_01c6

		IL_018f: ldarg 1
		IL_0193: brfalse IL_01bc

		IL_0198: ldarg 0
		IL_019c: ldc.i4 60000
		IL_01a1: clt
		IL_01a3: brfalse IL_01b2

		IL_01a8: ldc.i4 0
		IL_01ad: br IL_01b7

		IL_01b2: ldc.i4 6000

		IL_01b7: br IL_01c1

		IL_01bc: ldc.i4 0

		IL_01c1: br IL_01de

		IL_01c6: ldarg 1
		IL_01ca: brfalse IL_01d9

		IL_01cf: ldc.i4 12000
		IL_01d4: br IL_01de

		IL_01d9: ldc.i4 4000

		IL_01de: sub.ovf
		IL_01df: ldarg 2
		IL_01e3: brfalse IL_021f

		IL_01e8: ldarg 1
		IL_01ec: brfalse IL_01fb

		IL_01f1: ldc.i4 100000
		IL_01f6: br IL_0200

		IL_01fb: ldc.i4 75000

		IL_0200: ldarg 0
		IL_0204: cgt
		IL_0206: brfalse IL_0215

		IL_020b: ldc.i4 0
		IL_0210: br IL_021a

		IL_0215: ldc.i4 3000

		IL_021a: br IL_0224

		IL_021f: ldc.i4 0

		IL_0224: sub.ovf

		IL_0225: br IL_022f

		IL_022a: ldc.i4 0

		IL_022f: ret
	} // end of method AirExports::OrderTotal

} // end of class AIRSharp.Generated.AirExports
