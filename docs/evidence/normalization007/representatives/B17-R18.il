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
		// Code size: 329 (0x149)
		.maxstack 3

		IL_0000: ldc.i4 0
		IL_0005: ldarg 0
		IL_0009: clt
		IL_000b: brfalse IL_0143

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
		IL_0078: brfalse IL_00d1

		IL_007d: ldarg 0
		IL_0081: ldc.i4 75000
		IL_0086: clt
		IL_0088: brfalse IL_0097

		IL_008d: ldc.i4 0
		IL_0092: br IL_00cc

		IL_0097: ldarg 1
		IL_009b: brfalse IL_00b3

		IL_00a0: ldc.i4 100000
		IL_00a5: ldarg 0
		IL_00a9: cgt
		IL_00ab: ldc.i4.0
		IL_00ac: ceq
		IL_00ae: br IL_00b8

		IL_00b3: ldc.i4 1

		IL_00b8: brfalse IL_00c7

		IL_00bd: ldc.i4 3000
		IL_00c2: br IL_00cc

		IL_00c7: ldc.i4 0

		IL_00cc: br IL_00d6

		IL_00d1: ldc.i4 0

		IL_00d6: sub.ovf
		IL_00d7: ldarg 0
		IL_00db: ldc.i4 55000
		IL_00e0: clt
		IL_00e2: brfalse IL_00f1

		IL_00e7: ldc.i4 1
		IL_00ec: br IL_0129

		IL_00f1: ldarg 1
		IL_00f5: brfalse IL_0124

		IL_00fa: ldarg 0
		IL_00fe: ldc.i4 60000
		IL_0103: clt
		IL_0105: brfalse IL_0114

		IL_010a: ldc.i4 0
		IL_010f: br IL_011f

		IL_0114: ldarg 0
		IL_0118: ldc.i4 61000
		IL_011d: clt

		IL_011f: br IL_0129

		IL_0124: ldc.i4 0

		IL_0129: brfalse IL_0138

		IL_012e: ldc.i4 2500
		IL_0133: br IL_013d

		IL_0138: ldc.i4 0

		IL_013d: add.ovf
		IL_013e: br IL_0148

		IL_0143: ldc.i4 0

		IL_0148: ret
	} // end of method AirExports::OrderTotal

} // end of class AIRSharp.Generated.AirExports
