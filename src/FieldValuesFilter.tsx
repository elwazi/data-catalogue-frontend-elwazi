import React, {useEffect, useState} from 'react';
import {GetListParams, useDataProvider, useResourceContext, useTranslate} from 'ra-core';
import {Button, Count, FilterList, FilterListItem} from 'ra-ui-materialui';
import {Box, Collapse, Typography} from '@mui/material';
import {ExpandLess, ExpandMore} from '@mui/icons-material';
import {
    getSampleSizeRangeLabel,
    SAMPLE_SIZE_RANGES,
} from './sampleSizeRanges';

interface Props {
    column: string;
    valueGetter?: Function;
    // Optional explicit label; when omitted the i18n field label is used
    label?: string;
    // Optional filter scoping the facet values and counts (e.g. { d_domain: 'Omics' })
    baseFilter?: Record<string, any>;
}

// Interface for values that might be objects with a name property
interface NamedValue {
    name: string;
    [key: string]: any;
}

function toTitleCase(str: string): string {
    return str
        .split(' ') // Split the string into an array of words
        .map((word: string) => word.charAt(0).toUpperCase() + word.slice(1).toLowerCase()) // Capitalize the first letter of each word and make the rest lowercase
        .join(' '); // Join the array back into a string
}

function getDistinctArray(array: any[], key: string | null = null): any[] {
    return array.reduce((acc: any[], currentItem: any) => {
        // Determine the value to compare for distinctiveness
        const valueToCompare = key ? currentItem[key] : currentItem;

        // Check if the valueToCompare is already in the accumulator
        if (!acc.some((item: any) => {
            // Compare item based on the key or valueToCompare directly
            return key ? item[key] === valueToCompare : item === valueToCompare;
        })) {
            acc.push(currentItem);
        }

        return acc;
    }, []);
}

// Helper function to check if a value is a NamedValue
function isNamedValue(value: any): value is NamedValue {
    return typeof value === 'object' && value !== null && 'name' in value;
}

// Check if a field should be treated as comma-separated (multi-value)
const isCommaSeparatedField = (column: string): boolean => {
    return [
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
    ].includes(column);
};

const isSampleSizeField = (column: string): boolean => column === 'd_subjects';

// Persist open/closed state across remounts (filter selection updates the URL and remounts the sidebar)
const collapseStateByKey = new Map<string, boolean>();

export const FieldValuesFilter = (
    {
        column,
        valueGetter,
        label,
        baseFilter
    }: Props) => {
    const dataProvider = useDataProvider();
    const resource = useResourceContext();
    const translate = useTranslate();
    // Stable dependency key so changing baseFilter re-fetches, without re-running on every render
    const baseFilterKey = JSON.stringify(baseFilter ?? {});
    const collapseKey = `${resource}:${column}:${baseFilterKey}`;

    const [columnValues, setColumnValues] = useState<(string | NamedValue)[]>([]);
    const [isCollapsed, setIsCollapsed] = useState(() =>
        collapseStateByKey.has(collapseKey) ? collapseStateByKey.get(collapseKey)! : true
    );
    const [counts, setCounts] = useState<Record<string, number>>({});

    // Use the explicit label when provided, otherwise fall back to the i18n field label
    const buttonLabel = label ?? toTitleCase(translate(`resources.${resource}.fields.${column}`))

    const toggleCollapse = () => {
        setIsCollapsed((prev) => {
            const next = !prev;
            collapseStateByKey.set(collapseKey, next);
            return next;
        });
    };
    const isSelected = (value: any, filters: any) => {
        const entries = Object.entries(value);
        if (!entries.length) return false;
        
        const [selectedKey, selectedValue] = entries[0];
        
        // Handle comma-separated fields
        if (isCommaSeparatedField(selectedKey)) {
            // Check if we have any filters for this field
            return selectedKey in filters && 
                   Array.isArray(filters[selectedKey]) && 
                   filters[selectedKey].includes(selectedValue);
        }
        
        // Regular field handling (also used for sample-size ranges)
        let existingFilters = filters?.[selectedKey] || [];
        return existingFilters?.includes(selectedValue);
    };
    
    const toggleFilter = (value: any, filters: any) => {
        const entries = Object.entries(value);
        if (!entries.length) return filters;
        
        const [selectedKey, selectedValue] = entries[0];
        
        // Handle comma-separated fields
        if (isCommaSeparatedField(selectedKey)) {
            if (selectedKey in filters) {
                if (filters[selectedKey].includes(selectedValue)) {
                    // Remove the value from filter
                    filters[selectedKey] = filters[selectedKey].filter((v: any) => v !== selectedValue);
                    if (filters[selectedKey].length === 0) {
                        delete filters[selectedKey];
                    }
                } else {
                    // Add the value to filter
                    filters[selectedKey].push(selectedValue);
                }
            } else {
                // Create new filter
                filters[selectedKey] = [selectedValue];
            }
            
            return filters;
        }
        
        // Regular field handling (also used for sample-size ranges)
        if (selectedKey in filters) {
            if (filters?.[selectedKey].includes(selectedValue)) {
                filters[selectedKey] = filters[selectedKey].filter((v: any) => v !== selectedValue)
                if (filters[selectedKey].length == 0) {
                    delete filters[selectedKey];
                }
            } else {
                filters[selectedKey].push(selectedValue)
            }
        } else {
            filters[selectedKey] = [selectedValue]
        }
        return filters;
    };

    const splitValues = (value: string) => {
        return value.split(',').map((v: string) => v.trim()).filter(v => v !== '');
    };

    useEffect(() => {
        const fetchColumnValues = async () => {
            try {
                const { data } = await dataProvider.getList(resource, {
                    pagination: { page: 1, perPage: 1000 },
                    sort: { field: 'id', order: 'ASC' },
                    filter: baseFilter ?? {},
                } as GetListParams);

                // Sample Size: group into ordered ranges with totals
                if (isSampleSizeField(column)) {
                    const countMap: Record<string, number> = {};
                    SAMPLE_SIZE_RANGES.forEach((range) => {
                        countMap[range.label] = 0;
                    });

                    data.forEach((record: any) => {
                        const raw = valueGetter?.(record) ?? record[column];
                        const rangeLabel = getSampleSizeRangeLabel(raw);
                        if (rangeLabel) {
                            countMap[rangeLabel] = (countMap[rangeLabel] || 0) + 1;
                        }
                    });

                    const rangesWithCounts = SAMPLE_SIZE_RANGES
                        .map((range) => range.label)
                        .filter((rangeLabel) => countMap[rangeLabel] > 0);

                    setColumnValues(rangesWithCounts);
                    setCounts(countMap);
                    return;
                }

                const cleanValues = data.map((item: any) => (valueGetter?.(item) ?? item[column]))
                    .filter(value => value !== undefined && value !== null)
                    .flatMap(i => typeof i === 'string' ? splitValues(i) : i)
                    .map(i => {
                        if (isNamedValue(i)) {
                            i.name = i.name.trim();
                        }
                        return i;
                    })
                    .filter(i => isNamedValue(i) ? (i.name !== '') : true)
                    .filter(value => value !== '');

                let distinctValues: (string | NamedValue)[] = [];
                if (cleanValues.length > 0 && isNamedValue(cleanValues[0])) {
                    distinctValues = getDistinctArray(cleanValues, 'name');
                } else {
                    // Use Array.from() to convert Set to array for better TypeScript compatibility
                    distinctValues = Array.from(new Set(cleanValues)).sort();
                }
                setColumnValues(distinctValues);

                // Calculate counts for all fields
                const countMap: Record<string, number> = {};
                distinctValues.forEach((value: string | NamedValue) => {
                    const valueStr = isNamedValue(value) ? value.name : String(value);
                    // Count records containing this value
                    let count;
                    
                    if (isCommaSeparatedField(column)) {
                        // For comma-separated fields, check if the value is in the comma-separated list
                        count = data.filter(record => {
                            if (!record[column]) return false;
                            const values = record[column].split(',').map((v: string) => v.trim());
                            return values.includes(valueStr);
                        }).length;
                    } else {
                        // For regular fields, check exact match
                        count = data.filter(record => {
                            return record[column] === valueStr;
                        }).length;
                    }
                    
                    countMap[valueStr] = count;
                });
                setCounts(countMap);
            } catch (error) {
                console.error(`Error fetching column values for column ${column} of resource ${resource}:`, error);
            }
        };

        fetchColumnValues();
        // eslint-disable-next-line react-hooks/exhaustive-deps
    }, [
        dataProvider,
        column,
        resource,
        valueGetter,
        baseFilterKey
    ]);

    // Custom Count component that uses our pre-calculated counts for all fields
    const CustomCount = ({ value }: { value: string }) => {
        // Use pre-calculated counts for all fields
        return <span>{counts[value] || 0}</span>;
    };

    return (
        <div style={{maxHeight: '300px', overflowY: 'auto'}}>
            <Button onClick={toggleCollapse}
                    label={buttonLabel}>
                {isCollapsed ? <ExpandMore/> : <ExpandLess/>}
            </Button>
            <Collapse in={!isCollapsed}>
                {/* hide FilterList's label and icon because they are shown with the Collapse controls */}
                <FilterList
                    label=""
                    icon={null}
                >
                    {columnValues
                        .filter(value => value !== '')
                        .filter(value => {
                            // Filter out items with count 0
                            const valueStr = isNamedValue(value) ? value.name : String(value);
                            return counts[valueStr] > 0;
                        })
                        .map(value => {
                            const valueStr = isNamedValue(value) ? value.name : String(value);
                            
                            // Create a simple filter object with the value
                            const filterValue = { [column]: valueStr };
                            
                            return (
                                <FilterListItem
                                    label={
                                        <Box display="flex" justifyContent="space-between">
                                            <Typography>{valueStr}</Typography>
                                            <CustomCount value={valueStr} />
                                        </Box>
                                    }
                                    key={JSON.stringify(filterValue)}
                                    value={filterValue}
                                    isSelected={isSelected}
                                    toggleFilter={toggleFilter}
                                />
                            );
                        })}
                </FilterList>
            </Collapse>
        </div>
    );
};
