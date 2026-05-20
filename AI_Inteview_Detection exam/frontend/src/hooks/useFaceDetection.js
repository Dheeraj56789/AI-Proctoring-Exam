import { useState, useEffect, useCallback, useRef } from 'react';
import * as faceapi from '@vladmandic/face-api';

/**
 * Custom React Hook: useFaceDetection
 * 
 * Purpose:
 * Performs real-time client-side face and landmark detection using face-api.js.
 * Periodically captures video frames and transmits them to the proctoring backend
 * for full gaze, posture, and whisper analysis.
 * 
 * Design Solutions & Technical Safeguards:
 * 1. Resilient CDN Model Loading: Pre-loads the specialized TinyFaceDetector and Landmark models
 *    directly from JsDelivr CDN to reduce app bundle size.
 * 2. Recursive Asynchronous Loop Safety (Closure Bug Fix): Uses a mutable `isActiveRef` state pointer
 *    to guarantee that if the assessment is ended, any currently-awaiting face-api promise completes
 *    silently without scheduling another frame. This completely prevents resource leak cascades and CPU spiking.
 * 3. Base64 JPEG Compression: Compresses captured frames to lightweight data URIs (~0.8 quality)
 *    before uploading to backend to save local network bandwidth.
 */
export function useFaceDetection(videoRef, sessionId, isActive = false) {
  // Flag indicating whether the face-api model weights are loaded and ready.
  const [isModelLoaded, setIsModelLoaded] = useState(false);
  
  // Array holding the active face detections and landmarks in the current frame.
  const [faces, setFaces] = useState([]);
  
  // Reference to the absolute overlay canvas; passed to the GazeOverlay component.
  const canvasRef = useRef(null);
  
  // Tracks the active timer ID so we can cancel pending loops.
  const requestRef = useRef(null);
  
  // Timestamp tracker for throttling backend analytics submissions to 1 FPS (1000ms).
  const lastAnalyzeTime = useRef(0);

  // Safeguard Ref against React Closure Trap in recursive async loops.
  // Stores the latest "isActive" status dynamically so the running loop always reads up-to-date state.
  const isActiveRef = useRef(isActive);
  useEffect(() => {
    isActiveRef.current = isActive;
  }, [isActive]);

  /**
   * Effect Hook: Load Model Weights
   * Downloads pre-trained neural network weights from vladmandic CDN on hook mount.
   * - TinyFaceDetector: Optimized lightweight CNN for speedy bounding-box face detection in-browser.
   * - FaceLandmark68Net: Localizes 68 high-precision keypoints (eyes, nose, lips, jawline).
   */
  useEffect(() => {
    const loadModels = async () => {
      try {
        const MODEL_URL = 'https://cdn.jsdelivr.net/npm/@vladmandic/face-api/model/';
        await Promise.all([
          faceapi.nets.tinyFaceDetector.loadFromUri(MODEL_URL),
          faceapi.nets.faceLandmark68Net.loadFromUri(MODEL_URL),
        ]);
        setIsModelLoaded(true);
      } catch (err) {
        console.error("Failed to load face-api models:", err);
      }
    };
    loadModels();
  }, []);

  /**
   * captureFrame:
   * Dynamically constructs an off-screen HTMLCanvasElement, captures the current pixel grid
   * from the active <video> stream, scales it to match native webcam dimensions,
   * and encodes it as a high-compression JPEG Base64 string.
   */
  const captureFrame = useCallback(() => {
    if (!videoRef.current) return null;
    const video = videoRef.current;
    if (video.readyState !== 4) return null; // Ensure video has enough buffered frames (HAVE_ENOUGH_DATA)

    const canvas = document.createElement('canvas');
    canvas.width = video.videoWidth;
    canvas.height = video.videoHeight;
    const ctx = canvas.getContext('2d');
    
    // Draw current video frame onto offscreen canvas
    ctx.drawImage(video, 0, 0, canvas.width, canvas.height);
    
    // Compress and convert to base64
    return canvas.toDataURL('image/jpeg', 0.8);
  }, [videoRef]);

  /**
   * sendFrameToBackend:
   * Packages the base64 JPEG into a multipart/form-data payload
   * and posts it asynchronously to the FastAPI proctoring end-point.
   */
  const sendFrameToBackend = useCallback(async (base64Image) => {
    if (!sessionId) return;
    try {
      const formData = new FormData();
      formData.append('frame', base64Image);

      const res = await fetch(`http://localhost:8000/sessions/${sessionId}/analyze`, {
        method: 'POST',
        body: formData,
      });
      if (!res.ok) {
        console.error("Failed to send frame to backend proctoring system");
      }
    } catch (err) {
      console.error("Proctoring API connection error:", err);
    }
  }, [sessionId]);

  /**
   * detectFaces:
   * The core recursive proctoring loop.
   * Runs at ~10 FPS locally for landmark visualization, and uploads 1 FPS to the server.
   */
  const detectFaces = useCallback(async () => {
    const performDetection = async () => {
      // READ FROM REF: If proctoring is stopped, exit immediately.
      // This solves the closure trap where a pending face-api model call would
      // wake up and queue another frame even after the session was ended.
      if (!isActiveRef.current || !isModelLoaded || !videoRef.current || videoRef.current.readyState !== 4) {
        if (isActiveRef.current) {
          requestRef.current = setTimeout(performDetection, 200);
        }
        return;
      }

      try {
        // Run lightweight tiny face detector + landmark identification
        const detections = await faceapi.detectAllFaces(
          videoRef.current, 
          new faceapi.TinyFaceDetectorOptions()
        ).withFaceLandmarks();
        
        // Update states for drawing visual gaze indicators in overlay
        setFaces(detections);

        // Upload frame to the proctoring server exactly once per second (1000ms) to conserve network
        const now = Date.now();
        if (now - lastAnalyzeTime.current > 1000) {
          lastAnalyzeTime.current = now;
          const b64 = captureFrame();
          if (b64) {
            sendFrameToBackend(b64);
          }
        }
      } catch (err) {
        console.warn("Detection warning (safe to ignore if video is unloading):", err);
      }
      
      // Schedule the next frame evaluation with a 100ms throttle
      if (isActiveRef.current) {
        requestRef.current = setTimeout(performDetection, 100);
      }
    };

    performDetection();
  }, [isModelLoaded, videoRef, sendFrameToBackend, captureFrame]);

  /**
   * Effect Hook: Loop Orchestration
   * Starts the recursive face detection loop when monitoring becomes active.
   * Automatically clears any pending timeouts on component unmount or state change.
   */
  useEffect(() => {
    if (isActive) {
      detectFaces();
    }
    return () => {
      clearTimeout(requestRef.current);
    };
  }, [isActive, detectFaces]);

  return { isModelLoaded, faces, canvasRef };
}

