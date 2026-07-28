/** Ordered sample-size buckets for the Sample Size sidebar filter. */
export const SAMPLE_SIZE_RANGES: { label: string; min: number; max: number }[] = [
    { label: '0 to 100', min: 0, max: 100 },
    { label: '101 to 1,000', min: 101, max: 1000 },
    { label: '1,001 to 10,000', min: 1001, max: 10000 },
    { label: '10,001 to 100,000', min: 10001, max: 100000 },
    { label: '100,001+', min: 100001, max: Number.POSITIVE_INFINITY },
];

/** Parse a d_subjects value to a number (handles thousand separators). */
export function parseSampleSize(value: unknown): number | null {
    if (value === undefined || value === null || value === '') return null;
    if (typeof value === 'number' && Number.isFinite(value)) return value;

    const cleaned = String(value).replace(/[,\s]/g, '').trim();
    if (!cleaned || cleaned.toUpperCase() === 'N/A') return null;

    const parsed = Number(cleaned);
    return Number.isFinite(parsed) ? parsed : null;
}

/** Return the range label for a sample-size value, or null if not numeric. */
export function getSampleSizeRangeLabel(value: unknown): string | null {
    const n = parseSampleSize(value);
    if (n === null) return null;

    const range = SAMPLE_SIZE_RANGES.find((r) => n >= r.min && n <= r.max);
    return range?.label ?? null;
}

/** True if the record's sample size falls in any of the selected range labels. */
export function matchesSampleSizeRanges(value: unknown, selectedRanges: string[]): boolean {
    if (!selectedRanges.length) return true;
    const label = getSampleSizeRangeLabel(value);
    return label !== null && selectedRanges.includes(label);
}
