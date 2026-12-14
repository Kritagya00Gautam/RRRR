// Who may do what. Mirrors CAN in backend/bish_api/security.py: keep the two in step.
export const CAN = {
  read_dashboard: ["viewer", "reporter", "facility_incharge", "provincial_officer", "national_admin"],
  report_stock: ["reporter", "facility_incharge", "provincial_officer", "national_admin"],
  manage_transfers: ["facility_incharge", "provincial_officer", "national_admin"],
  plan: ["provincial_officer", "national_admin"],
  read_forecast: ["viewer", "facility_incharge", "provincial_officer", "national_admin", "researcher", "reporter"],
  audit: ["provincial_officer", "national_admin"],
  admin: ["national_admin"],
};

export const can = (role, capability) => (CAN[capability] || []).includes(role);

// Same wording as the server's 403, so both modes read alike.
export const deniedMessage = (role) => `Your role (${role || "signed out"}) cannot do this.`;
