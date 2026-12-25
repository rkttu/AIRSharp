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
		// Code size: 578 (0x242)
		.maxstack 3

		IL_0000: ldc.i4 0
		IL_0005: ldarg 0
		IL_0009: clt
		IL_000b: brfalse IL_023c

		IL_0010: ldarg 0
		IL_0014: ldarg 0
		IL_0018: ldc.i4 100000
		IL_001d: clt
		IL_001f: brfalse IL_005e

		IL_0024: ldarg 1
		IL_0028: brfalse IL_0040

		IL_002d: ldc.i4 60000
		IL_0032: ldarg 0
		IL_0036: cgt
		IL_0038: ldc.i4.0
		IL_0039: ceq
		IL_003b: br IL_0045

		IL_0040: ldc.i4 0

		IL_0045: brfalse IL_0054

		IL_004a: ldc.i4 6000
		IL_004f: br IL_0059

		IL_0054: ldc.i4 0

		IL_0059: br IL_0076

		IL_005e: ldarg 1
		IL_0062: brfalse IL_0071

		IL_0067: ldc.i4 12000
		IL_006c: br IL_0076

		IL_0071: ldc.i4 4000

		IL_0076: sub.ovf
		IL_0077: ldarg 2
		IL_007b: brfalse IL_00a6

		IL_0080: ldarg 1
		IL_0084: brfalse IL_0093

		IL_0089: ldc.i4 100000
		IL_008e: br IL_0098

		IL_0093: ldc.i4 75000

		IL_0098: ldarg 0
		IL_009c: cgt
		IL_009e: ldc.i4.0
		IL_009f: ceq
		IL_00a1: br IL_00ab

		IL_00a6: ldc.i4 0

		IL_00ab: brfalse IL_00ba

		IL_00b0: ldc.i4 3000
		IL_00b5: br IL_00bf

		IL_00ba: ldc.i4 0

		IL_00bf: sub.ovf
		IL_00c0: ldc.i4 55000
		IL_00c5: clt
		IL_00c7: brfalse IL_0187

		IL_00cc: ldarg 0
		IL_00d0: ldarg 0
		IL_00d4: ldc.i4 100000
		IL_00d9: clt
		IL_00db: brfalse IL_011a

		IL_00e0: ldarg 1
		IL_00e4: brfalse IL_00fc

		IL_00e9: ldc.i4 60000
		IL_00ee: ldarg 0
		IL_00f2: cgt
		IL_00f4: ldc.i4.0
		IL_00f5: ceq
		IL_00f7: br IL_0101

		IL_00fc: ldc.i4 0

		IL_0101: brfalse IL_0110

		IL_0106: ldc.i4 6000
		IL_010b: br IL_0115

		IL_0110: ldc.i4 0

		IL_0115: br IL_0132

		IL_011a: ldarg 1
		IL_011e: brfalse IL_012d

		IL_0123: ldc.i4 12000
		IL_0128: br IL_0132

		IL_012d: ldc.i4 4000

		IL_0132: sub.ovf
		IL_0133: ldarg 2
		IL_0137: brfalse IL_0162

		IL_013c: ldarg 1
		IL_0140: brfalse IL_014f

		IL_0145: ldc.i4 100000
		IL_014a: br IL_0154

		IL_014f: ldc.i4 75000

		IL_0154: ldarg 0
		IL_0158: cgt
		IL_015a: ldc.i4.0
		IL_015b: ceq
		IL_015d: br IL_0167

		IL_0162: ldc.i4 0

		IL_0167: brfalse IL_0176

		IL_016c: ldc.i4 3000
		IL_0171: br IL_017b

		IL_0176: ldc.i4 0

		IL_017b: sub.ovf
		IL_017c: ldc.i4 2500
		IL_0181: add.ovf
		IL_0182: br IL_0237

		IL_0187: ldarg 0
		IL_018b: ldarg 0
		IL_018f: ldc.i4 100000
		IL_0194: clt
		IL_0196: brfalse IL_01d5

		IL_019b: ldarg 1
		IL_019f: brfalse IL_01b7

		IL_01a4: ldc.i4 60000
		IL_01a9: ldarg 0
		IL_01ad: cgt
		IL_01af: ldc.i4.0
		IL_01b0: ceq
		IL_01b2: br IL_01bc

		IL_01b7: ldc.i4 0

		IL_01bc: brfalse IL_01cb

		IL_01c1: ldc.i4 6000
		IL_01c6: br IL_01d0

		IL_01cb: ldc.i4 0

		IL_01d0: br IL_01ed

		IL_01d5: ldarg 1
		IL_01d9: brfalse IL_01e8

		IL_01de: ldc.i4 12000
		IL_01e3: br IL_01ed

		IL_01e8: ldc.i4 4000

		IL_01ed: sub.ovf
		IL_01ee: ldarg 2
		IL_01f2: brfalse IL_021d

		IL_01f7: ldarg 1
		IL_01fb: brfalse IL_020a

		IL_0200: ldc.i4 100000
		IL_0205: br IL_020f

		IL_020a: ldc.i4 75000

		IL_020f: ldarg 0
		IL_0213: cgt
		IL_0215: ldc.i4.0
		IL_0216: ceq
		IL_0218: br IL_0222

		IL_021d: ldc.i4 0

		IL_0222: brfalse IL_0231

		IL_0227: ldc.i4 3000
		IL_022c: br IL_0236

		IL_0231: ldc.i4 0

		IL_0236: sub.ovf

		IL_0237: br IL_0241

		IL_023c: ldc.i4 0

		IL_0241: ret
	} // end of method AirExports::OrderTotal

} // end of class AIRSharp.Generated.AirExports
