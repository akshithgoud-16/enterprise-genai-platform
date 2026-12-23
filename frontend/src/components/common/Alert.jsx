import { AlertCircle, CheckCircle2, Info } from "lucide-react";

const styles = {
  error: { icon: AlertCircle, className: "alert-error" },
  success: { icon: CheckCircle2, className: "alert-success" },
  info: { icon: Info, className: "alert-info" },
};

export default function Alert({ type = "error", children, className = "" }) {
  const { icon: Icon, className: style } = styles[type] || styles.error;
  return (
    <div className={`alert ${style} ${className}`} role={type === "error" ? "alert" : "status"}>
      <Icon size={17} aria-hidden="true" />
      <span>{children}</span>
    </div>
  );
}
