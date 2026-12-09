
const input = document.getElementById('resumeInput');
const dropZone = document.getElementById('dropZone');
const fileChosen = document.getElementById('fileChosen');
const fileName = document.getElementById('fileName');

// Selected Resume File
input.addEventListener('change', () => {
    if (input.files.length) {
        fileName.textContent = input.files[0].name;
        fileChosen.classList.remove('hidden');
    } else {
        fileName.textContent = '';
        fileChosen.classList.add('hidden');
    }
});

// Drag and Drop
['dragover', 'dragleave', 'drop'].forEach(evt => {
    dropZone.addEventListener(evt, e => {
        e.preventDefault();

        if (evt === 'dragover') {
            dropZone.style.borderColor = '#059669';
            dropZone.style.backgroundColor = '#d1fae5';
        } else {
            dropZone.style.borderColor = '';
            dropZone.style.backgroundColor = '';
        }

        if (evt === 'drop' && e.dataTransfer.files.length) {
            const files = new DataTransfer();

            files.items.add(e.dataTransfer.files[0]);
            input.files = files.files;

            input.dispatchEvent(new Event('change'));
        }
    });
});

// Resume Analysis Loading Overlay
document.getElementById('uploadForm').addEventListener('submit', () => {
    document.getElementById('loadingOverlay')
        .classList.replace('hidden', 'flex');
});

// AJAX Delete Handler for Resume History
document.querySelectorAll('.delete-resume-form').forEach(form => {

    let deleting = false;

    form.addEventListener('submit', async (e) => {

        e.preventDefault();

        if (deleting) return;

        if (!confirm('Are you sure you want to delete this analysis?')) {
            return;
        }

        const card = form.closest('.ph-resume-history-card');
        const button = form.querySelector('button[type="submit"]');
        const url = form.getAttribute('action');

        const csrfToken = form.querySelector(
            '[name=csrfmiddlewaretoken]'
        ).value;

        deleting = true;

        if (button) {
            button.disabled = true;
            button.style.opacity = '0.5';
            button.style.cursor = 'not-allowed';
        }

        try {

            const response = await fetch(url, {
                method: 'POST',
                headers: {
                    'X-CSRFToken': csrfToken,
                    'X-Requested-With': 'XMLHttpRequest'
                }
            });

            const data = await response.json();

            if (response.ok && data.status === 'success') {

                if (card) {
                    card.remove();

                    const history = document.querySelector(
                        '.ph-resume-history'
                    );

                    if (
                        history &&
                        !history.querySelector('.ph-resume-history-card')
                    ) {
                        history.remove();
                    }

                } else {
                    window.location.reload();
                }

                return;
            }

            alert('Error: ' + (data.message || 'Unable to delete analysis.'));

        } catch (err) {

            console.error('Delete error:', err);
            alert('Failed to delete the record.');

        }

        deleting = false;

        if (button) {
            button.disabled = false;
            button.style.opacity = '';
            button.style.cursor = '';
        }

    });

});
