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
		// Code size: 407 (0x197)
		.maxstack 4

		IL_0000: ldc.i4 0
		IL_0005: ldarg 0
		IL_0009: clt
		IL_000b: brfalse IL_0191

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
		IL_00c0: ldarg 0
		IL_00c4: ldarg 0
		IL_00c8: ldc.i4 100000
		IL_00cd: clt
		IL_00cf: brfalse IL_010e

		IL_00d4: ldarg 1
		IL_00d8: brfalse IL_00f0

		IL_00dd: ldc.i4 60000
		IL_00e2: ldarg 0
		IL_00e6: cgt
		IL_00e8: ldc.i4.0
		IL_00e9: ceq
		IL_00eb: br IL_00f5

		IL_00f0: ldc.i4 0

		IL_00f5: brfalse IL_0104

		IL_00fa: ldc.i4 6000
		IL_00ff: br IL_0109

		IL_0104: ldc.i4 0

		IL_0109: br IL_0126

		IL_010e: ldarg 1
		IL_0112: brfalse IL_0121

		IL_0117: ldc.i4 12000
		IL_011c: br IL_0126

		IL_0121: ldc.i4 4000

		IL_0126: sub.ovf
		IL_0127: ldarg 2
		IL_012b: brfalse IL_0156

		IL_0130: ldarg 1
		IL_0134: brfalse IL_0143

		IL_0139: ldc.i4 100000
		IL_013e: br IL_0148

		IL_0143: ldc.i4 75000

		IL_0148: ldarg 0
		IL_014c: cgt
		IL_014e: ldc.i4.0
		IL_014f: ceq
		IL_0151: br IL_015b

		IL_0156: ldc.i4 0

		IL_015b: brfalse IL_016a

		IL_0160: ldc.i4 3000
		IL_0165: br IL_016f

		IL_016a: ldc.i4 0

		IL_016f: sub.ovf
		IL_0170: ldc.i4 55000
		IL_0175: clt
		IL_0177: brfalse IL_0186

		IL_017c: ldc.i4 2500
		IL_0181: br IL_018b

		IL_0186: ldc.i4 0

		IL_018b: add.ovf
		IL_018c: br IL_0196

		IL_0191: ldc.i4 0

		IL_0196: ret
	} // end of method AirExports::OrderTotal

} // end of class AIRSharp.Generated.AirExports
