using ThorNeonU32x4=uint32x4_t;
static inline void
drawThorNativeRow(const uint32_t *row, uint32_t *panel)
{
	const ThorNeonU32x4 opaque = vdupq_n_u32(0xff000000u);
	for (uint32_t x = 0; x < 1440; x += 16) {
		const auto a = vld1q_u32(row + x);
		const auto b = vld1q_u32(row + x + 4);
		const auto c = vld1q_u32(row + x + 8);
		const auto d = vld1q_u32(row + x + 12);
		vst1q_u32(panel + x, vorrq_u32(a, opaque));
		vst1q_u32(panel + x + 4, vorrq_u32(b, opaque));
		vst1q_u32(panel + x + 8, vorrq_u32(c, opaque));
		vst1q_u32(panel + x + 12, vorrq_u32(d, opaque));
	}
}