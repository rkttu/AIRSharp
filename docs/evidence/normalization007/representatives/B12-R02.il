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
		// Code size: 395 (0x18b)
		.maxstack 5

		IL_0000: ldc.i4 0
		IL_0005: ldarg 0
		IL_0009: clt
		IL_000b: brfalse IL_0185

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
		IL_00bf: ldarg 0
		IL_00c3: ldarg 0
		IL_00c7: ldc.i4 100000
		IL_00cc: clt
		IL_00ce: brfalse IL_010a

		IL_00d3: ldarg 1
		IL_00d7: brfalse IL_0100

		IL_00dc: ldarg 0
		IL_00e0: ldc.i4 60000
		IL_00e5: clt
		IL_00e7: brfalse IL_00f6

		IL_00ec: ldc.i4 0
		IL_00f1: br IL_00fb

		IL_00f6: ldc.i4 6000

		IL_00fb: br IL_0105

		IL_0100: ldc.i4 0

		IL_0105: br IL_0122

		IL_010a: ldarg 1
		IL_010e: brfalse IL_011d

		IL_0113: ldc.i4 12000
		IL_0118: br IL_0122

		IL_011d: ldc.i4 4000

		IL_0122: sub.ovf
		IL_0123: ldarg 2
		IL_0127: brfalse IL_0163

		IL_012c: ldarg 1
		IL_0130: brfalse IL_013f

		IL_0135: ldc.i4 100000
		IL_013a: br IL_0144

		IL_013f: ldc.i4 75000

		IL_0144: ldarg 0
		IL_0148: cgt
		IL_014a: brfalse IL_0159

		IL_014f: ldc.i4 0
		IL_0154: br IL_015e

		IL_0159: ldc.i4 3000

		IL_015e: br IL_0168

		IL_0163: ldc.i4 0

		IL_0168: sub.ovf
		IL_0169: cgt
		IL_016b: brfalse IL_017a

		IL_0170: ldc.i4 2500
		IL_0175: br IL_017f

		IL_017a: ldc.i4 0

		IL_017f: add.ovf
		IL_0180: br IL_018a

		IL_0185: ldc.i4 0

		IL_018a: ret
	} // end of method AirExports::OrderTotal

} // end of class AIRSharp.Generated.AirExports
