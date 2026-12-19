//! PCM conversion with a C ABI, matching NumPy's float32/truncation policy.

/// # Safety
/// The caller supplies non-overlapping buffers valid for `count` elements.
#[unsafe(no_mangle)]
pub unsafe extern "C" fn gemma_pcm16(input: *const f32, output: *mut i16, count: usize) {
    let input = unsafe { std::slice::from_raw_parts(input, count) };
    let output = unsafe { std::slice::from_raw_parts_mut(output, count) };
    for (sample, target) in input.iter().zip(output.iter_mut()) {
        let value = if sample.is_nan() { 0.0 } else { sample.clamp(-1.0, 1.0) };
        *target = (value * 32767.0) as i16;
    }
}
