import { useState, useEffect, useRef, useCallback } from 'react';

/**
 * Custom React Hook: useWebcam
 * 
 * Purpose:
 * Provides unified, highly resilient access to the user's web camera.
 * Correctly handles media stream requests, device track release, and DOM canvas/video binding
 * to prevent persistent hardware lockouts or memory leaks.
 * 
 * Technical Design Solution (Infinite Loop Fix):
 * Resolves the camera "blinking/cross icon" infinite loop bug.
 * The browser's camera was restarting infinitely because the mount `useEffect` in the view page
 * depended on `stopWebcam`. However, `stopWebcam` closed over the reactive `stream` state,
 * causing its function reference to change every time the camera started.
 * This triggered React's effect cleanup (which stopped the camera) immediately followed by the new effect (which restarted it).
 * 
 * We solve this by storing the active stream in a mutable `streamRef`.
 * This allows both `startWebcam` and `stopWebcam` to have 100% stable references (empty dependency arrays),
 * guaranteeing they never trigger extraneous hook or view effects.
 */
export function useWebcam() {
  // videoRef is bound to the target <video> DOM element in the UI.
  const videoRef = useRef(null);
  
  // Local state holding the active media stream object from navigator.mediaDevices.
  const [stream, setStream] = useState(null);
  
  // Holds any error message (e.g., permission denied, camera in use).
  const [error, setError] = useState(null);

  // Mutable ref pointing to the active media stream to decouple callback dependencies from reactive state.
  const streamRef = useRef(null);

  /**
   * startWebcam:
   * Requests authorization to access the camera device.
   * Configured for user-facing capture at a standard 640x480 resolution (optimized for AI detection)
   * with audio disabled to conserve bandwidth and respect privacy.
   */
  const startWebcam = useCallback(async () => {
    try {
      // Prompt user for camera permissions with standard constraints
      const mediaStream = await navigator.mediaDevices.getUserMedia({
        video: { width: 640, height: 480, facingMode: 'user' },
        audio: false
      });
      streamRef.current = mediaStream;
      setStream(mediaStream);
      setError(null);
    } catch (err) {
      console.error("Error accessing webcam: ", err);
      setError("Unable to access the camera. Please allow permissions.");
    }
  }, []);

  /**
   * stopWebcam:
   * Explicitly shuts down the camera.
   * Crucial for releasing hardware locks so other apps can use the webcam immediately.
   */
  const stopWebcam = useCallback(() => {
    if (streamRef.current) {
      // Loop through all tracks (video/audio) and stop each one individually.
      streamRef.current.getTracks().forEach(track => {
        if (track.readyState === 'live') {
          track.stop();
        }
      });
      streamRef.current = null;
      setStream(null);
    }
    // Remove the object source from the HTMLVideoElement to flush remaining frames.
    if (videoRef.current) {
      videoRef.current.srcObject = null;
    }
  }, []);

  /**
   * Effect Hook: Bind stream to video element
   * Runs whenever the stream state or videoRef instance changes.
   * Ensures the HTMLVideoElement receives the media stream seamlessly.
   */
  useEffect(() => {
    if (videoRef.current && stream) {
      videoRef.current.srcObject = stream;
    } else if (videoRef.current && !stream) {
      videoRef.current.srcObject = null;
    }
  }, [stream, videoRef]);

  /**
   * Effect Hook: Component Lifecycle Cleanup
   * Ensures that if the component containing the webcam hook is unmounted or destroyed,
   * all media capture sessions are terminated and the webcam LED light goes off.
   */
  useEffect(() => {
    return () => {
      if (streamRef.current) {
        streamRef.current.getTracks().forEach(track => {
          if (track.readyState === 'live') {
            track.stop();
          }
        });
      }
    };
  }, []);

  return { videoRef, stream, error, startWebcam, stopWebcam };
}


