import { Input, Space, Button, Tag } from "antd";
import { SearchOutlined, ClearOutlined } from "@ant-design/icons";
import { useState } from "react";

const { Search } = Input;

export type FilterType =
  | "all"
  | "has_errors"
  | "has_warnings"
  | "no_deps"
  | "many_deps";

export interface FilterState {
  search: string;
  type: FilterType;
}

interface SubTaskFiltersProps {
  onFilterChange: (filters: FilterState) => void;
  errorCount?: number;
  warningCount?: number;
}

export const SubTaskFilters: React.FC<SubTaskFiltersProps> = ({
  onFilterChange,
  errorCount = 0,
  warningCount = 0,
}) => {
  const [search, setSearch] = useState("");
  const [activeFilter, setActiveFilter] = useState<FilterType>("all");

  const handleSearchChange = (value: string) => {
    setSearch(value);
    onFilterChange({ search: value, type: activeFilter });
  };

  const handleFilterClick = (type: FilterType) => {
    setActiveFilter(type);
    onFilterChange({ search, type });
  };

  const handleClear = () => {
    setSearch("");
    setActiveFilter("all");
    onFilterChange({ search: "", type: "all" });
  };

  const hasActiveFilters = search !== "" || activeFilter !== "all";

  return (
    <Space direction="vertical" style={{ width: "100%", marginBottom: 16 }}>
      {/* Search Bar */}
      <Search
        placeholder="Search subtasks by description..."
        value={search}
        onChange={(e) => handleSearchChange(e.target.value)}
        onSearch={handleSearchChange}
        prefix={<SearchOutlined />}
        allowClear
      />

      {/* Filter Buttons */}
      <Space wrap>
        <Button
          size="small"
          type={activeFilter === "all" ? "primary" : "default"}
          onClick={() => handleFilterClick("all")}
        >
          All
        </Button>

        <Button
          size="small"
          type={activeFilter === "has_errors" ? "primary" : "default"}
          onClick={() => handleFilterClick("has_errors")}
          danger={errorCount > 0}
        >
          Has Errors
          {errorCount > 0 && (
            <Tag
              color="red"
              style={{ marginLeft: 4, fontSize: 11, padding: "0 4px" }}
            >
              {errorCount}
            </Tag>
          )}
        </Button>

        <Button
          size="small"
          type={activeFilter === "has_warnings" ? "primary" : "default"}
          onClick={() => handleFilterClick("has_warnings")}
        >
          Has Warnings
          {warningCount > 0 && (
            <Tag
              color="orange"
              style={{ marginLeft: 4, fontSize: 11, padding: "0 4px" }}
            >
              {warningCount}
            </Tag>
          )}
        </Button>

        <Button
          size="small"
          type={activeFilter === "no_deps" ? "primary" : "default"}
          onClick={() => handleFilterClick("no_deps")}
        >
          No Dependencies
        </Button>

        <Button
          size="small"
          type={activeFilter === "many_deps" ? "primary" : "default"}
          onClick={() => handleFilterClick("many_deps")}
        >
          Many Dependencies (3+)
        </Button>

        {/* Clear Filters */}
        {hasActiveFilters && (
          <Button
            size="small"
            icon={<ClearOutlined />}
            onClick={handleClear}
          >
            Clear
          </Button>
        )}
      </Space>
    </Space>
  );
};
