/**
 * هزازي سبورت — أدوات الجداول المشتركة (تصدير CSV بدعم العربية لبرنامج Excel + التصفح)
 */

export function exportToCsv(filename, headers, rows) {
  const escapeCell = (val) => {
    const str = String(val ?? '').replace(/"/g, '""');
    return `"${str}"`;
  };

  const lines = [
    headers.map(escapeCell).join(','),
    ...rows.map((row) => row.map(escapeCell).join(','))
  ];

  // إضافة BOM (\uFEFF) ليقرأ برنامج Excel الحروف العربية بشكل سليم 100%
  const blob = new Blob(['\uFEFF' + lines.join('\r\n')], {
    type: 'text/csv;charset=utf-8;'
  });

  const url = URL.createObjectURL(blob);
  const link = document.createElement('a');
  link.href = url;
  link.download = filename;
  document.body.appendChild(link);
  link.click();
  link.remove();
  URL.revokeObjectURL(url);
}

export function renderPagination({ totalItems, page, pageSize }) {
  const totalPages = Math.max(1, Math.ceil(totalItems / pageSize));
  const start = totalItems === 0 ? 0 : (page - 1) * pageSize + 1;
  const end = Math.min(totalItems, page * pageSize);

  const pages = [];
  for (let p = 1; p <= totalPages; p++) {
    pages.push(
      `<button type="button" class="page-btn ${p === page ? 'active' : ''}" data-page="${p}">${p}</button>`
    );
  }

  return `
    <div class="table-pagination">
      <div>عرض <strong class="num">${start}–${end}</strong> من أصل <strong class="num">${totalItems}</strong> سجل</div>
      <div class="pagination-pages">
        <button type="button" class="page-btn" data-page="${page - 1}" ${page <= 1 ? 'disabled' : ''}>السابق</button>
        ${pages.join('')}
        <button type="button" class="page-btn" data-page="${page + 1}" ${page >= totalPages ? 'disabled' : ''}>التالي</button>
      </div>
    </div>
  `;
}
