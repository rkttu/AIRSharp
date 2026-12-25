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
		// Code size: 566 (0x236)
		.maxstack 2

		IL_0000: ldarg 1
		IL_0004: brfalse IL_0150

		IL_0009: ldarg 2
		IL_000d: brfalse IL_00b1

		IL_0012: ldarg 0
		IL_0016: ldc.i4 60000
		IL_001b: clt
		IL_001d: brfalse IL_0064

		IL_0022: ldarg 0
		IL_0026: ldc.i4 55000
		IL_002b: clt
		IL_002d: brfalse IL_005b

		IL_0032: ldarg 0
		IL_0036: ldc.i4 1
		IL_003b: clt
		IL_003d: brfalse IL_004c

		IL_0042: ldc.i4 0
		IL_0047: br IL_0056

		IL_004c: ldarg 0
		IL_0050: ldc.i4 2500
		IL_0055: add.ovf

		IL_0056: br IL_005f

		IL_005b: ldarg 0

		IL_005f: br IL_00ac

		IL_0064: ldarg 0
		IL_0068: ldc.i4 100000
		IL_006d: clt
		IL_006f: brfalse IL_00a2

		IL_0074: ldarg 0
		IL_0078: ldc.i4 61000
		IL_007d: clt
		IL_007f: brfalse IL_0093

		IL_0084: ldarg 0
		IL_0088: ldc.i4 -3500
		IL_008d: add.ovf
		IL_008e: br IL_009d

		IL_0093: ldarg 0
		IL_0097: ldc.i4 -6000
		IL_009c: add.ovf

		IL_009d: br IL_00ac

		IL_00a2: ldarg 0
		IL_00a6: ldc.i4 -15000
		IL_00ab: add.ovf

		IL_00ac: br IL_014b

		IL_00b1: ldarg 0
		IL_00b5: ldc.i4 60000
		IL_00ba: clt
		IL_00bc: brfalse IL_0103

		IL_00c1: ldarg 0
		IL_00c5: ldc.i4 55000
		IL_00ca: clt
		IL_00cc: brfalse IL_00fa

		IL_00d1: ldarg 0
		IL_00d5: ldc.i4 1
		IL_00da: clt
		IL_00dc: brfalse IL_00eb

		IL_00e1: ldc.i4 0
		IL_00e6: br IL_00f5

		IL_00eb: ldarg 0
		IL_00ef: ldc.i4 2500
		IL_00f4: add.ovf

		IL_00f5: br IL_00fe

		IL_00fa: ldarg 0

		IL_00fe: br IL_014b

		IL_0103: ldarg 0
		IL_0107: ldc.i4 100000
		IL_010c: clt
		IL_010e: brfalse IL_0141

		IL_0113: ldarg 0
		IL_0117: ldc.i4 61000
		IL_011c: clt
		IL_011e: brfalse IL_0132

		IL_0123: ldarg 0
		IL_0127: ldc.i4 -3500
		IL_012c: add.ovf
		IL_012d: br IL_013c

		IL_0132: ldarg 0
		IL_0136: ldc.i4 -6000
		IL_013b: add.ovf

		IL_013c: br IL_014b

		IL_0141: ldarg 0
		IL_0145: ldc.i4 -12000
		IL_014a: add.ovf

		IL_014b: br IL_0235

		IL_0150: ldarg 2
		IL_0154: brfalse IL_01d9

		IL_0159: ldarg 0
		IL_015d: ldc.i4 75000
		IL_0162: clt
		IL_0164: brfalse IL_01ab

		IL_0169: ldarg 0
		IL_016d: ldc.i4 55000
		IL_0172: clt
		IL_0174: brfalse IL_01a2

		IL_0179: ldarg 0
		IL_017d: ldc.i4 1
		IL_0182: clt
		IL_0184: brfalse IL_0193

		IL_0189: ldc.i4 0
		IL_018e: br IL_019d

		IL_0193: ldarg 0
		IL_0197: ldc.i4 2500
		IL_019c: add.ovf

		IL_019d: br IL_01a6

		IL_01a2: ldarg 0

		IL_01a6: br IL_01d4

		IL_01ab: ldarg 0
		IL_01af: ldc.i4 100000
		IL_01b4: clt
		IL_01b6: brfalse IL_01ca

		IL_01bb: ldarg 0
		IL_01bf: ldc.i4 -3000
		IL_01c4: add.ovf
		IL_01c5: br IL_01d4

		IL_01ca: ldarg 0
		IL_01ce: ldc.i4 -7000
		IL_01d3: add.ovf

		IL_01d4: br IL_0235

		IL_01d9: ldarg 0
		IL_01dd: ldc.i4 55000
		IL_01e2: clt
		IL_01e4: brfalse IL_0212

		IL_01e9: ldarg 0
		IL_01ed: ldc.i4 1
		IL_01f2: clt
		IL_01f4: brfalse IL_0203

		IL_01f9: ldc.i4 0
		IL_01fe: br IL_020d

		IL_0203: ldarg 0
		IL_0207: ldc.i4 2500
		IL_020c: add.ovf

		IL_020d: br IL_0235

		IL_0212: ldarg 0
		IL_0216: ldc.i4 100000
		IL_021b: clt
		IL_021d: brfalse IL_022b

		IL_0222: ldarg 0
		IL_0226: br IL_0235

		IL_022b: ldarg 0
		IL_022f: ldc.i4 -4000
		IL_0234: add.ovf

		IL_0235: ret
	} // end of method AirExports::OrderTotal

} // end of class AIRSharp.Generated.AirExports
