import { Box, Typography, Breadcrumbs, Link } from '@mui/material';
import { useNavigate } from 'react-router-dom';

export interface BreadcrumbCrumb {
    label: string;
    to?: string;
}

interface PageHeaderProps {
    title: string;
    /** Trail after Home. The last crumb is the current page. Defaults to the title. */
    crumbs?: BreadcrumbCrumb[];
    /** List pages show the title under the trail. Detail pages use their own heading. */
    showTitle?: boolean;
}

const crumbLinkSx = {
    color: '#c13f27',
    textDecoration: 'none',
    cursor: 'pointer',
    '&:hover': {
        textDecoration: 'underline',
    },
};

export const PageHeader = ({ title, crumbs, showTitle = true }: PageHeaderProps) => {
    const navigate = useNavigate();
    const trail = crumbs ?? [{ label: title }];

    return (
        <Box
            sx={{
                backgroundColor: '#FFF3E0', // Same orange as navbar hover
                py: 3,
                px: 3,
                mb: 0,
                width: '100%',
                boxSizing: 'border-box',
            }}
        >
            <Breadcrumbs
                aria-label="breadcrumb"
                sx={{ mb: showTitle ? 2 : 0 }}
            >
                <Link
                    component="button"
                    variant="body2"
                    onClick={() => navigate('/')}
                    sx={crumbLinkSx}
                >
                    Home
                </Link>
                {trail.map((crumb, index) => {
                    const isCurrent = index === trail.length - 1;
                    if (isCurrent || !crumb.to) {
                        return (
                            <Typography key={`${crumb.label}-${index}`} variant="body2" color="text.primary">
                                {crumb.label}
                            </Typography>
                        );
                    }
                    return (
                        <Link
                            key={`${crumb.label}-${index}`}
                            component="button"
                            variant="body2"
                            onClick={() => navigate(crumb.to!)}
                            sx={crumbLinkSx}
                        >
                            {crumb.label}
                        </Link>
                    );
                })}
            </Breadcrumbs>

            {showTitle && (
                <Typography
                    variant="h4"
                    sx={{
                        color: '#c13f27',
                        fontWeight: 'bold',
                        mb: 0,
                    }}
                >
                    {title}
                </Typography>
            )}

            <Box
                sx={{
                    width: '100%',
                    height: '1px',
                    backgroundColor: '#fcc300', // Same orange as navbar accent
                    mt: 2,
                }}
            />
        </Box>
    );
};

/** Detail pages: Home / {section} / {current}, using the same header as list pages. */
export const DetailPageHeader = ({
    section,
    sectionPath,
    current,
}: {
    section: string;
    sectionPath: string;
    current: string;
}) => (
    <PageHeader
        title={current}
        showTitle={false}
        crumbs={[
            { label: section, to: sectionPath },
            { label: current },
        ]}
    />
);

export default PageHeader;

