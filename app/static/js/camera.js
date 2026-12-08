'use strict';

const cameraPanel = document.querySelector('[data-camera]');
if (cameraPanel) {
    const video = cameraPanel.querySelector('video');
    const canvas = cameraPanel.querySelector('canvas');
    const idle = cameraPanel.querySelector('.camera-idle');
    const status = cameraPanel.querySelector('[data-camera-status]');
    const badge = cameraPanel.querySelector('.badge');
    const start = cameraPanel.querySelector('[data-camera-start]');
    const stop = cameraPanel.querySelector('[data-camera-stop]');
    const capture = cameraPanel.querySelector('[data-camera-capture]');
    const picker = cameraPanel.querySelector('[data-device-picker]');
    const devices = cameraPanel.querySelector('[data-camera-select]');
    const enroll = cameraPanel.dataset.mode === 'enroll';
    const csrf = document.querySelector('meta[name=csrf-token]').content;
    let stream;
    let frames = [];
    let generation = 0;
    let controller;

    function tell(message, state = '') {
        status.textContent = message;
        status.className = 'camera-feedback ' + state;
    }

    function updateBadge(active) {
        badge.classList.toggle('badge-open', active);
        badge.classList.toggle('badge-draft', !active);
        badge.lastChild.textContent = active ? 'Camera on' : 'Camera off';
    }

    function closeCamera() {
        generation += 1;
        controller?.abort();
        stream?.getTracks().forEach(track => track.stop());
        stream = undefined;
        frames = [];
        video.srcObject = null;
        video.hidden = true;
        idle.hidden = false;
        capture.hidden = stop.hidden = picker.hidden = true;
        start.hidden = false;
        start.disabled = capture.disabled = false;
        updateBadge(false);
    }

    async function enableCamera(deviceId) {
        if (!navigator.mediaDevices?.getUserMedia) {
            tell('Camera access is unavailable in this browser or connection. Use officer verification or a supported browser.', 'error');
            return;
        }
        closeCamera();
        const attempt = generation;
        start.disabled = true;
        tell('Camera initializing. Allow browser permission to continue.');
        try {
            const opened = await navigator.mediaDevices.getUserMedia({
                video: { width: { ideal: 960 }, height: { ideal: 720 },
                    ...(deviceId ? { deviceId: { exact: deviceId } } : { facingMode: 'user' }) },
                audio: false
            });
            if (attempt !== generation) {
                opened.getTracks().forEach(track => track.stop());
                return;
            }
            stream = opened;
            video.srcObject = stream;
            await video.play();
            if (attempt !== generation) return;
            stream.getVideoTracks()[0].addEventListener('ended', () => {
                closeCamera();
                tell('The camera disconnected. Reconnect it, retry, or ask an officer.', 'error');
            }, { once: true });
            video.hidden = false;
            idle.hidden = start.hidden = true;
            capture.hidden = stop.hidden = false;
            updateBadge(true);
            tell(enroll ? 'Position your face in the guide and capture sample 1 of 3.' : 'Position your face in the guide, then select Verify face.');
            const available = (await navigator.mediaDevices.enumerateDevices()).filter(device => device.kind === 'videoinput');
            if (attempt !== generation || available.length < 2) return;
            devices.replaceChildren(...available.map((device, index) => new Option(device.label || 'Camera ' + (index + 1), device.deviceId)));
            devices.value = stream.getVideoTracks()[0].getSettings().deviceId || deviceId || devices.options[0].value;
            picker.hidden = false;
        } catch (error) {
            if (attempt !== generation) return;
            closeCamera();
            const messages = {
                NotAllowedError: 'Camera permission denied. Change the browser permission or ask an officer.',
                NotFoundError: 'No camera was found. Connect a camera or ask an officer.',
                NotReadableError: 'The camera is busy or disconnected. Close other camera apps and try again.'
            };
            tell(messages[error.name] || 'The camera could not start. Retry or ask an officer.', 'error');
        } finally {
            start.disabled = false;
        }
    }

    async function post(data, signal) {
        const response = await fetch(cameraPanel.dataset.endpoint, {
            method: 'POST', signal, headers: { 'Content-Type': 'application/json', 'X-CSRFToken': csrf },
            body: JSON.stringify(data)
        });
        const result = await response.json();
        if (!response.ok) throw new Error(result.message || 'Verification failed. Please try again.');
        return result;
    }

    async function takeFrame() {
        if (!stream || !video.videoWidth) {
            tell('Wait until the camera preview appears.', 'error');
            return;
        }
        const attempt = generation;
        const ratio = Math.min(1, 960 / Math.max(video.videoWidth, video.videoHeight));
        canvas.width = Math.floor(video.videoWidth * ratio);
        canvas.height = Math.floor(video.videoHeight * ratio);
        canvas.getContext('2d', { alpha: false }).drawImage(video, 0, 0, canvas.width, canvas.height);
        const frame = canvas.toDataURL('image/jpeg', .83).split(',', 2)[1];
        canvas.width = canvas.height = 0;
        controller = new AbortController();
        const { signal } = controller;
        capture.disabled = true;
        tell(enroll ? 'Checking image quality…' : 'Verifying identity…');
        try {
            if (enroll) {
                if (frames.includes(frame)) throw new Error('This frame repeats the previous sample. Pause and capture again.');
                await post({ sample: frame }, signal);
                if (attempt !== generation) return;
                frames.push(frame);
                if (frames.length < 3) {
                    tell('Face detected. Sample ' + frames.length + ' of 3 accepted.', 'success');
                    return;
                }
                tell('Saving the protected template…');
            }
            const result = await post(enroll ? { frames } : { frame }, signal);
            if (attempt !== generation) return;
            closeCamera();
            tell(result.message, 'success');
            window.location.assign(result.next);
        } catch (error) {
            if (attempt !== generation) return;
            if (frames.length === 3) frames = [];
            tell(error instanceof SyntaxError ? 'The session expired or the server could not process the frame. Reload and try again.' : error.message, 'error');
        } finally {
            if (attempt === generation) capture.disabled = false;
        }
    }

    start.addEventListener('click', () => enableCamera(devices.value));
    devices.addEventListener('change', () => enableCamera(devices.value));
    stop.addEventListener('click', () => { closeCamera(); tell('Camera stopped.'); });
    capture.addEventListener('click', takeFrame);
    window.addEventListener('pagehide', closeCamera);
    document.addEventListener('visibilitychange', () => {
        if (document.hidden && stream) {
            closeCamera();
            tell('Camera paused while the tab was hidden. Start it again when ready.');
        }
    });
    document.addEventListener('submit', event => {
        if (event.target.action.endsWith('/terminal/cancel') || event.target.action.endsWith('/terminal/manual')) closeCamera();
    });
}
