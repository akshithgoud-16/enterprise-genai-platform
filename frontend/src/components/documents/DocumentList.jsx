import { FileText } from "lucide-react";

const statusNames = {
  pending_ingestion: "Pending ingestion",
  processing: "Processing",
  completed: "Completed",
  failed: "Failed",
};

function formatDate(value) {
  if (!value) return "—";
  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? "—" : date.toLocaleDateString(undefined, { month: "short", day: "numeric", year: "numeric" });
}

export default function DocumentList({ documents }) {
  if (!documents.length) {
    return (
      <div className="empty-state">
        <div className="empty-icon"><FileText size={22} /></div>
        <h3>No documents yet</h3>
        <p>Upload a PDF, DOCX, or TXT file to add it to your assistant's knowledge base.</p>
      </div>
    );
  }

  return (
    <div className="document-list-wrap">
      <table className="document-table">
        <thead><tr><th>FILE</th><th>TYPE</th><th>UPLOADED</th><th>STATUS</th></tr></thead>
        <tbody>
          {documents.map((document) => {
            const status = document.status || "unknown";
            return (
              <tr key={document.id}>
                <td><div className="file-cell"><span className="file-icon"><FileText size={17} /></span><span className="file-name" title={document.original_filename}>{document.original_filename}</span></div></td>
                <td><span className="type-label">{(document.source_type || document.mime_type?.split("/").pop() || "file").toUpperCase()}</span></td>
                <td className="muted-cell">{formatDate(document.created_at)}</td>
                <td><span className={`status-pill status-${status}`}>{statusNames[status] || status.replaceAll("_", " ")}</span>{document.processing_error && <div className="processing-error">{document.processing_error}</div>}</td>
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}
