export type Role = "platform_admin" | "tenant_admin" | "license_manager" | "auditor" | "viewer";

export type Capability =
  | "organization:read"
  | "member:read"
  | "member:manage"
  | "catalog:read"
  | "license:read"
  | "license:manage"
  | "activation:read"
  | "activation:manage"
  | "billing:read"
  | "billing:manage"
  | "audit:read";

export interface SessionUser {
  id: string;
  email: string;
  is_platform_admin: boolean;
}

export interface OrganizationSummary {
  id: string;
  name: string;
  slug: string;
  role: Role | null;
  status?: ResourceStatus;
}

export interface SessionPayload {
  access_token: string;
  token_type: "bearer";
  user: SessionUser;
  organizations: OrganizationSummary[];
  active_organization_id: string | null;
  capabilities: Capability[];
}

export interface Page<T> {
  items: T[];
  total: number;
  page: number;
  page_size: number;
}

export type ResourceStatus =
  | "active"
  | "inactive"
  | "suspended"
  | "revoked"
  | "expired"
  | "trialing"
  | "past_due"
  | "unpaid"
  | "canceled"
  | "incomplete_expired";

export interface OverviewSummary {
  organizations: number;
  members: number;
  active_licenses: number;
  device_slots_used: number;
  device_slots_total: number;
  subscription_status: ResourceStatus | null;
  recent_audit_events: AuditEvent[];
}

export interface Member {
  id: string;
  user_id: string;
  email: string;
  role: Role;
  status: ResourceStatus;
  created_at: string;
}

export interface Product {
  id: string;
  name: string;
  slug: string;
  audience: string;
  is_active: boolean;
}

export interface Plan {
  id: string;
  product_id: string;
  name: string;
  stripe_price_id: string | null;
  max_devices: number;
  entitlements: Record<string, boolean | number | string>;
  slug: string;
  is_active: boolean;
}

export interface LicenseSummary {
  id: string;
  label: string;
  product_name: string;
  organization_id: string;
  product_id: string;
  plan_id: string | null;
  plan_name: string | null;
  subscription_id: string | null;
  status: ResourceStatus;
  devices_used: number;
  max_devices: number;
  expires_at: string | null;
  revision: number;
  created_at: string;
}

export interface DeviceActivation {
  id: string;
  license_id: string;
  label: string | null;
  device_key_hash: string;
  status: ResourceStatus;
  first_seen_at: string;
  last_seen_at: string;
}

export interface LicenseDetail extends LicenseSummary {
  activations: DeviceActivation[];
}

export interface CreatedLicense {
  license: LicenseSummary;
  activation_credential: string;
}

export interface SubscriptionSummary {
  id: string | null;
  plan_id: string | null;
  status: ResourceStatus | "none";
  current_period_start: string | null;
  current_period_end: string | null;
}

export interface WebhookEventSummary {
  id: string;
  event_type: string;
  status: "pending" | "processed" | "failed";
  received_at: string;
}

export interface AuditEvent {
  id: string;
  organization_id: string | null;
  actor_user_id: string | null;
  action: string;
  resource_type: string;
  resource_id: string | null;
  outcome: "success" | "denied" | "failure";
  details: Record<string, unknown>;
  created_at: string;
}

export interface OrganizationDetail extends OrganizationSummary {
  status: ResourceStatus;
}
