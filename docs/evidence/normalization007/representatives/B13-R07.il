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
		// Code size: 461 (0x1cd)
		.maxstack 4

		IL_0000: ldc.i4 0
		IL_0005: ldarg 0
		IL_0009: clt
		IL_000b: brfalse IL_01c7

		IL_0010: ldarg 0
		IL_0014: ldarg 1
		IL_0018: brfalse IL_005b

		IL_001d: ldarg 0
		IL_0021: ldc.i4 100000
		IL_0026: clt
		IL_0028: brfalse IL_0051

		IL_002d: ldarg 0
		IL_0031: ldc.i4 60000
		IL_0036: clt
		IL_0038: brfalse IL_0047

		IL_003d: ldc.i4 0
		IL_0042: br IL_004c

		IL_0047: ldc.i4 6000

		IL_004c: br IL_0056

		IL_0051: ldc.i4 12000

		IL_0056: br IL_007a

		IL_005b: ldarg 0
		IL_005f: ldc.i4 100000
		IL_0064: clt
		IL_0066: brfalse IL_0075

		IL_006b: ldc.i4 0
		IL_0070: br IL_007a

		IL_0075: ldc.i4 4000

		IL_007a: sub.ovf
		IL_007b: ldarg 2
		IL_007f: brfalse IL_00d5

		IL_0084: ldarg 1
		IL_0088: brfalse IL_00b1

		IL_008d: ldarg 0
		IL_0091: ldc.i4 100000
		IL_0096: clt
		IL_0098: brfalse IL_00a7

		IL_009d: ldc.i4 0
		IL_00a2: br IL_00ac

		IL_00a7: ldc.i4 3000

		IL_00ac: br IL_00d0

		IL_00b1: ldarg 0
		IL_00b5: ldc.i4 75000
		IL_00ba: clt
		IL_00bc: brfalse IL_00cb

		IL_00c1: ldc.i4 0
		IL_00c6: br IL_00d0

		IL_00cb: ldc.i4 3000

		IL_00d0: br IL_00da

		IL_00d5: ldc.i4 0

		IL_00da: sub.ovf
		IL_00db: ldarg 0
		IL_00df: ldarg 1
		IL_00e3: brfalse IL_0126

		IL_00e8: ldarg 0
		IL_00ec: ldc.i4 100000
		IL_00f1: clt
		IL_00f3: brfalse IL_011c

		IL_00f8: ldarg 0
		IL_00fc: ldc.i4 60000
		IL_0101: clt
		IL_0103: brfalse IL_0112

		IL_0108: ldc.i4 0
		IL_010d: br IL_0117

		IL_0112: ldc.i4 6000

		IL_0117: br IL_0121

		IL_011c: ldc.i4 12000

		IL_0121: br IL_0145

		IL_0126: ldarg 0
		IL_012a: ldc.i4 100000
		IL_012f: clt
		IL_0131: brfalse IL_0140

		IL_0136: ldc.i4 0
		IL_013b: br IL_0145

		IL_0140: ldc.i4 4000

		IL_0145: sub.ovf
		IL_0146: ldarg 2
		IL_014a: brfalse IL_01a0

		IL_014f: ldarg 1
		IL_0153: brfalse IL_017c

		IL_0158: ldarg 0
		IL_015c: ldc.i4 100000
		IL_0161: clt
		IL_0163: brfalse IL_0172

		IL_0168: ldc.i4 0
		IL_016d: br IL_0177

		IL_0172: ldc.i4 3000

		IL_0177: br IL_019b

		IL_017c: ldarg 0
		IL_0180: ldc.i4 75000
		IL_0185: clt
		IL_0187: brfalse IL_0196

		IL_018c: ldc.i4 0
		IL_0191: br IL_019b

		IL_0196: ldc.i4 3000

		IL_019b: br IL_01a5

		IL_01a0: ldc.i4 0

		IL_01a5: sub.ovf
		IL_01a6: ldc.i4 55000
		IL_01ab: clt
		IL_01ad: brfalse IL_01bc

		IL_01b2: ldc.i4 2500
		IL_01b7: br IL_01c1

		IL_01bc: ldc.i4 0

		IL_01c1: add.ovf
		IL_01c2: br IL_01cc

		IL_01c7: ldc.i4 0

		IL_01cc: ret
	} // end of method AirExports::OrderTotal

} // end of class AIRSharp.Generated.AirExports
