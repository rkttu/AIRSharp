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
		// Code size: 647 (0x287)
		.maxstack 3

		IL_0000: ldc.i4 0
		IL_0005: ldarg 0
		IL_0009: clt
		IL_000b: brfalse IL_0281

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
		IL_0078: brfalse IL_00bd

		IL_007d: ldarg 0
		IL_0081: ldc.i4 75000
		IL_0086: clt
		IL_0088: brfalse IL_0097

		IL_008d: ldc.i4 0
		IL_0092: br IL_00b8

		IL_0097: ldarg 1
		IL_009b: brfalse IL_00b3

		IL_00a0: ldc.i4 100000
		IL_00a5: ldarg 0
		IL_00a9: cgt
		IL_00ab: ldc.i4.0
		IL_00ac: ceq
		IL_00ae: br IL_00b8

		IL_00b3: ldc.i4 1

		IL_00b8: br IL_00c2

		IL_00bd: ldc.i4 0

		IL_00c2: brfalse IL_00d1

		IL_00c7: ldc.i4 3000
		IL_00cc: br IL_00d6

		IL_00d1: ldc.i4 0

		IL_00d6: sub.ovf
		IL_00d7: ldc.i4 55000
		IL_00dc: clt
		IL_00de: brfalse IL_01b5

		IL_00e3: ldarg 0
		IL_00e7: ldarg 0
		IL_00eb: ldc.i4 100000
		IL_00f0: clt
		IL_00f2: brfalse IL_012e

		IL_00f7: ldarg 1
		IL_00fb: brfalse IL_0124

		IL_0100: ldarg 0
		IL_0104: ldc.i4 60000
		IL_0109: clt
		IL_010b: brfalse IL_011a

		IL_0110: ldc.i4 0
		IL_0115: br IL_011f

		IL_011a: ldc.i4 6000

		IL_011f: br IL_0129

		IL_0124: ldc.i4 0

		IL_0129: br IL_0146

		IL_012e: ldarg 1
		IL_0132: brfalse IL_0141

		IL_0137: ldc.i4 12000
		IL_013c: br IL_0146

		IL_0141: ldc.i4 4000

		IL_0146: sub.ovf
		IL_0147: ldarg 2
		IL_014b: brfalse IL_0190

		IL_0150: ldarg 0
		IL_0154: ldc.i4 75000
		IL_0159: clt
		IL_015b: brfalse IL_016a

		IL_0160: ldc.i4 0
		IL_0165: br IL_018b

		IL_016a: ldarg 1
		IL_016e: brfalse IL_0186

		IL_0173: ldc.i4 100000
		IL_0178: ldarg 0
		IL_017c: cgt
		IL_017e: ldc.i4.0
		IL_017f: ceq
		IL_0181: br IL_018b

		IL_0186: ldc.i4 1

		IL_018b: br IL_0195

		IL_0190: ldc.i4 0

		IL_0195: brfalse IL_01a4

		IL_019a: ldc.i4 3000
		IL_019f: br IL_01a9

		IL_01a4: ldc.i4 0

		IL_01a9: sub.ovf
		IL_01aa: ldc.i4 2500
		IL_01af: add.ovf
		IL_01b0: br IL_027c

		IL_01b5: ldarg 0
		IL_01b9: ldarg 0
		IL_01bd: ldc.i4 100000
		IL_01c2: clt
		IL_01c4: brfalse IL_0200

		IL_01c9: ldarg 1
		IL_01cd: brfalse IL_01f6

		IL_01d2: ldarg 0
		IL_01d6: ldc.i4 60000
		IL_01db: clt
		IL_01dd: brfalse IL_01ec

		IL_01e2: ldc.i4 0
		IL_01e7: br IL_01f1

		IL_01ec: ldc.i4 6000

		IL_01f1: br IL_01fb

		IL_01f6: ldc.i4 0

		IL_01fb: br IL_0218

		IL_0200: ldarg 1
		IL_0204: brfalse IL_0213

		IL_0209: ldc.i4 12000
		IL_020e: br IL_0218

		IL_0213: ldc.i4 4000

		IL_0218: sub.ovf
		IL_0219: ldarg 2
		IL_021d: brfalse IL_0262

		IL_0222: ldarg 0
		IL_0226: ldc.i4 75000
		IL_022b: clt
		IL_022d: brfalse IL_023c

		IL_0232: ldc.i4 0
		IL_0237: br IL_025d

		IL_023c: ldarg 1
		IL_0240: brfalse IL_0258

		IL_0245: ldc.i4 100000
		IL_024a: ldarg 0
		IL_024e: cgt
		IL_0250: ldc.i4.0
		IL_0251: ceq
		IL_0253: br IL_025d

		IL_0258: ldc.i4 1

		IL_025d: br IL_0267

		IL_0262: ldc.i4 0

		IL_0267: brfalse IL_0276

		IL_026c: ldc.i4 3000
		IL_0271: br IL_027b

		IL_0276: ldc.i4 0

		IL_027b: sub.ovf

		IL_027c: br IL_0286

		IL_0281: ldc.i4 0

		IL_0286: ret
	} // end of method AirExports::OrderTotal

} // end of class AIRSharp.Generated.AirExports
