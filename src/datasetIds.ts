interface DatasetIdentity {
    d_name?: unknown;
    d_domain?: unknown;
    d_version?: unknown;
    record_id?: unknown;
}

/** Lowercase slug. Runs of non-alphanumeric characters become one hyphen. */
export const slugify = (value: unknown): string =>
    String(value ?? '')
        .toLowerCase()
        .replace(/[^a-z0-9]+/g, '-')
        .replace(/^-+|-+$/g, '');

export const datasetDisplayName = (record?: unknown): string => {
    const name = record && typeof record === 'object' && 'd_name' in record
        ? (record as { d_name?: unknown }).d_name
        : undefined;
    return typeof name === 'string' && name.trim() ? name.trim() : 'Untitled Dataset';
};

const baseId = (record: DatasetIdentity): string => {
    const name = slugify(record.d_name);
    if (name) return name;
    const recordId = slugify(record.record_id) || 'record';
    return `untitled-${recordId}`;
};

interface ProjectIdentity {
    p_acronym?: unknown;
    p_title?: unknown;
}

/** Name shown for a project: acronym, or the title when the acronym is blank. */
export const projectDisplayName = (record?: ProjectIdentity): string => {
    const acronym = typeof record?.p_acronym === 'string' ? record.p_acronym.trim() : '';
    const title = typeof record?.p_title === 'string' ? record.p_title.trim() : '';
    return acronym || title || 'Untitled Project';
};

/**
 * Stable project ids from the project name.
 * The REDCap record number is not part of the id.
 * A repeated name gets -2, -3, and so on.
 */
export const assignProjectIds = (records: ProjectIdentity[]): string[] => {
    const seen = new Map<string, number>();
    return records.map((record) => {
        const base = slugify(projectDisplayName(record)) || 'project';
        const n = (seen.get(base) || 0) + 1;
        seen.set(base, n);
        return n === 1 ? base : `${base}-${n}`;
    });
};

const withSuffix = (id: string, suffix: string): string => (suffix ? `${id}-${suffix}` : id);

const counts = (ids: string[]): Map<string, number> => {
    const map = new Map<string, number>();
    ids.forEach((id) => map.set(id, (map.get(id) || 0) + 1));
    return map;
};

/**
 * Stable dataset ids from the dataset name.
 * Empty names use untitled-{record_id}.
 * Colliding names append the domain, then the version, then a number.
 */
export const assignDatasetIds = (records: DatasetIdentity[]): string[] => {
    const bases = records.map(baseId);
    const baseCounts = counts(bases);

    const withDomain = records.map((record, i) => {
        const base = bases[i];
        if ((baseCounts.get(base) || 0) < 2) return base;
        return withSuffix(base, slugify(record.d_domain));
    });

    const domainCounts = counts(withDomain);
    const withVersion = records.map((record, i) => {
        const id = withDomain[i];
        if ((domainCounts.get(id) || 0) < 2) return id;
        return withSuffix(id, slugify(record.d_version));
    });

    const versionCounts = counts(withVersion);
    const seen = new Map<string, number>();
    return withVersion.map((id) => {
        if ((versionCounts.get(id) || 0) < 2) return id;
        const n = (seen.get(id) || 0) + 1;
        seen.set(id, n);
        return `${id}-${n}`;
    });
};
