import 'jspdf-autotable';

export function downloadJSON(sessionData) {
  const dataStr = "data:text/json;charset=utf-8," + encodeURIComponent(JSON.stringify(sessionData, null, 2));
  const downloadAnchorNode = document.createElement('a');
  downloadAnchorNode.setAttribute("href", dataStr);
  downloadAnchorNode.setAttribute("download", `session_${sessionData.session.id}_report.json`);
  document.body.appendChild(downloadAnchorNode);
  downloadAnchorNode.click();
  downloadAnchorNode.remove();
}

export async function downloadPDF(sessionData) {
  const { session } = sessionData;
  try {
    const res = await fetch(`http://localhost:8000/sessions/${session.id}/report/pdf`);
    if (!res.ok) throw new Error('Failed to fetch PDF report');
    const blob = await res.blob();
    const url = window.URL.createObjectURL(blob);
    const downloadAnchorNode = document.createElement('a');
    downloadAnchorNode.setAttribute("href", url);
    downloadAnchorNode.setAttribute("download", `session_${session.id}_report.pdf`);
    document.body.appendChild(downloadAnchorNode);
    downloadAnchorNode.click();
    downloadAnchorNode.remove();
    window.URL.revokeObjectURL(url);
  } catch (err) {
    console.error("Failed to download PDF", err);
    alert('Failed to download PDF report. Ensure the backend is running.');
  }
}
