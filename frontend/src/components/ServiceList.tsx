import type { ServiceResponse, ServiceType } from "@/lib/api-types";

interface ServiceListProps {
  services: ServiceResponse[];
  filterType?: ServiceType;
}

export function ServiceList({ services, filterType }: ServiceListProps) {
  const filtered = filterType ? services.filter((s) => s.type === filterType) : services;

  if (filtered.length === 0) {
    return (
      <p className="text-sm text-muted-foreground">
        {filterType ? `No ${filterType} services yet.` : "No services yet."}
      </p>
    );
  }

  return (
    <ul className="flex flex-col gap-2">
      {filtered.map((service) => (
        <li
          key={service.id}
          className="flex items-center justify-between rounded-lg border border-border px-3 py-2 text-sm"
        >
          <span className="font-medium">{service.name}</span>
          <span className="text-muted-foreground">
            {service.type}
            {service.db_type ? ` (${service.db_type})` : ""}
          </span>
        </li>
      ))}
    </ul>
  );
}
