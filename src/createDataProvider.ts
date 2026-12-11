import fakeDataProvider from "ra-data-fakerest";
import {DataProvider, GetListParams, GetListResult, fetchUtils} from "react-admin";
import {DC_API_DATA_PATH} from "./constants";
import {matchesSampleSizeRanges} from "./sampleSizeRanges";
import {assignDatasetIds, assignProjectIds} from "./datasetIds";
const httpClient = fetchUtils.fetchJson;

const apiUrl = DC_API_DATA_PATH;

// Helper function to group array items by a key
const groupBy = <T extends Record<string, any>>(array: T[], key: string): { [key: string]: T[] } => 
  array.reduce((acc: { [key: string]: T[] }, obj: T) => {
    (acc[obj[key]] = acc[obj[key]] || []).push(obj);
    return acc;
  }, {});

// Fields that contain comma-separated values
const commaSeparatedFields = [
    'd_domain',
    'd_countries',
    'du_permission',
    'dh_disease_status',
    'du_modifier',
    'dh_demographics',
    'dh_anthropometrics',
    'dh_vitals',
    'dh_general_medical',
    'dh_labs',
    'g_var_of_interest',
    'p_detect_method',
    'p_phenotype',
];

// Interface for record types
interface DataRecord {
  [key: string]: any;
}

// Custom data provider that handles comma-separated fields
const addCommaSeparatedFieldsHandling = (dataProvider: DataProvider): DataProvider => {
    const enhancedDataProvider: DataProvider = {
        ...dataProvider,
        getOne: async (resource: string, params: { id: string | number }) => {
            console.log('=== getOne called ===');
            console.log('Resource:', resource);
            console.log('ID:', params.id);
            console.log('ID type:', typeof params.id);
            try {
                const result = await dataProvider.getOne(resource, params);
                console.log('getOne result:', result);
                console.log('getOne result data:', result.data);
                console.log('===================');
                return result;
            } catch (error) {
                console.error('getOne error:', error);
                throw error;
            }
        },
        getList: (resource: string, params: GetListParams): Promise<GetListResult> => {
            const { filter, pagination, sort } = params;
            
            // Extract comma-separated field filters
            const commaSeparatedFilters: DataRecord = {};
            const regularFilters: DataRecord = { ...filter };
            
            // Process each comma-separated field
            commaSeparatedFields.forEach(field => {
                if (filter && field in filter) {
                    commaSeparatedFilters[field] = filter[field];
                    delete regularFilters[field];
                }
            });

            // Sample Size uses range labels (e.g. "0 to 100"), not exact values
            let sampleSizeRanges: string[] | null = null;
            if (filter && 'd_subjects' in filter) {
                const raw = filter.d_subjects;
                sampleSizeRanges = Array.isArray(raw) ? raw.map(String) : [String(raw)];
                delete regularFilters.d_subjects;
            }

            // Projects page: match acronym or title only, not description or other fields
            let projectNameQuery: string | null = null;
            if (typeof regularFilters.project_name === 'string') {
                projectNameQuery = regularFilters.project_name.trim().toLowerCase();
                delete regularFilters.project_name;
            }
            
            // Get ALL data first (no pagination at this level)
            return dataProvider.getList(resource, {
                ...params,
                filter: regularFilters,
                pagination: { page: 1, perPage: 1000 } // Get all data
            }).then((result: GetListResult) => {
                // Apply comma-separated filtering on the client side
                let filteredData = result.data;
                
                // Apply each comma-separated filter
                Object.entries(commaSeparatedFilters).forEach(([field, values]) => {
                    if (Array.isArray(values)) {
                        // For array of values, check if ANY value is in the comma-separated field
                        filteredData = filteredData.filter((record: DataRecord) => {
                            if (!record[field]) return false;
                            const recordValues = record[field].split(',').map((v: string) => v.trim());
                            // At least one of the filter values must match
                            return values.some((filterValue: string) => recordValues.includes(filterValue));
                        });
                    } else if (typeof values === 'string') {
                        // For a single value, check if it exists in the comma-separated field
                        filteredData = filteredData.filter((record: DataRecord) => {
                            if (!record[field]) return false;
                            const recordValues = record[field].split(',').map((v: string) => v.trim());
                            return recordValues.includes(values);
                        });
                    }
                });

                if (sampleSizeRanges && sampleSizeRanges.length > 0) {
                    filteredData = filteredData.filter((record: DataRecord) =>
                        matchesSampleSizeRanges(record.d_subjects, sampleSizeRanges as string[])
                    );
                }

                if (projectNameQuery) {
                    const nameQuery = projectNameQuery;
                    filteredData = filteredData.filter((record: DataRecord) => {
                        const acronym = String(record.p_acronym ?? '').toLowerCase();
                        const title = String(record.p_title ?? '').toLowerCase();
                        return acronym.includes(nameQuery) || title.includes(nameQuery);
                    });
                }

                // Apply sorting client-side if requested
                if (sort && sort.field) {
                    const { field, order } = sort;
                    filteredData = [...filteredData].sort((a: DataRecord, b: DataRecord) => {
                        const aValue = a[field];
                        const bValue = b[field];
                        if (aValue === bValue) return 0;
                        // Handle undefined/null safely to push them to the end
                        if (aValue === undefined || aValue === null) return 1;
                        if (bValue === undefined || bValue === null) return -1;
                        if (aValue < bValue) return order === 'ASC' ? -1 : 1;
                        if (aValue > bValue) return order === 'ASC' ? 1 : -1;
                        return 0;
                    });
                }

                // Calculate total count after filtering
                const totalCount = filteredData.length;
                
                // Apply pagination to the filtered data
                const { page = 1, perPage = 25 } = pagination || {};
                const startIndex = (page - 1) * perPage;
                const endIndex = startIndex + perPage;
                const paginatedData = filteredData.slice(startIndex, endIndex);
                
                return {
                    data: paginatedData,
                    total: totalCount
                };
            });
        }
    };
    
    return enhancedDataProvider;
};

export const createDataProvider = async (): Promise<DataProvider> => {
    const url = `${apiUrl}`;
    const response = await httpClient(url, {method: 'GET'});

    // Compute access priority so we can sort datasets by access request options
    const computeAccessPriority = (record: DataRecord): number => {
        const hasRepoUrl = typeof record.dap_repo_url === 'string' && record.dap_repo_url.trim() !== '';
        const hasUrlEmail = typeof record.dap_url_email === 'string' && record.dap_url_email.trim() !== '';
        const hasPrimaryEmail = typeof record.dap_primary_email === 'string' && record.dap_primary_email.trim() !== '';
        const hasOtherContact = typeof record.dap_other_contact_link === 'string' && record.dap_other_contact_link.trim() !== '';
        if (hasRepoUrl) return 0; // Access Request Portal first
        if (hasUrlEmail) return 1;
        if (hasPrimaryEmail) return 2;
        if (hasOtherContact) return 3;
        return 4; // Helpdesk fallback last
    };

    const catalogReadyDatasets = response.json.datasets.filter(
        (record: DataRecord) => record.d_catalogue_ready === 'Yes'
    );

    const projectIds = assignProjectIds(response.json.projects);
    const projectIdByRecordId: Record<string, string> = {};
    response.json.projects.forEach((record: DataRecord, i: number) => {
        const key = record.record_id;
        if (typeof key === 'string' && key.length > 0) {
            projectIdByRecordId[key] = projectIds[i];
        }
    });

    const datasetIds = assignDatasetIds(catalogReadyDatasets);
    const datasets = catalogReadyDatasets.map((record: DataRecord, i: number) => ({
        ...record,
        id: datasetIds[i],
        project_id: typeof record.record_id === 'string' ? projectIdByRecordId[record.record_id] : undefined,
        access_priority: computeAccessPriority(record),
    }));

    const datasetCounts = datasets.reduce((acc: Record<string, number>, record: DataRecord) => {
        const key = record.record_id;
        if (typeof key === 'string' && key.length > 0) {
            acc[key] = (acc[key] || 0) + 1;
        }
        return acc;
    }, {});

    let data = {
        datasets,
        projects: response.json.projects.map((record: DataRecord, i: number) => {
            const acronym = typeof record.p_acronym === 'string' ? record.p_acronym.trim() : '';
            const title = typeof record.p_title === 'string' ? record.p_title.trim() : '';
            return {
                dataset_count: datasetCounts[record.record_id] || 0,
                ...record,
                id: projectIds[i],
                // Acronym order; projects with no acronym fall in by title
                list_name: (acronym || title).toLowerCase(),
                p_keywords: record.p_keywords
                    .split(/[,;]/)
                    .map((i: string) => i.trim())
                    .map((i: string) => ({name: i}))
            };
        }),
    };
    
    // Create the base data provider and enhance it with comma-separated fields handling
    const baseDataProvider = fakeDataProvider(data, true);
    const provider = addCommaSeparatedFieldsHandling(baseDataProvider);
    const getOne = provider.getOne.bind(provider);
    provider.getOne = async (resource, params) => {
        if (resource === 'projects' && typeof params.id === 'string') {
            const slug = projectIdByRecordId[params.id];
            if (slug && slug !== params.id) {
                const result = await getOne(resource, { ...params, id: slug });
                return { ...result, data: { ...result.data, id: params.id, url_id: slug } };
            }
        }
        return getOne(resource, params);
    };
    return provider;
};