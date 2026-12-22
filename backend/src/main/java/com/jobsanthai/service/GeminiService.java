package com.jobsanthai.service;

import com.fasterxml.jackson.core.JsonProcessingException;
import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.ObjectMapper;
import com.jobsanthai.dto.ExtractedProfileDto;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.http.MediaType;
import org.springframework.stereotype.Service;
import org.springframework.web.client.RestClient;

import java.util.List;
import java.util.Map;
import java.util.regex.Matcher;
import java.util.regex.Pattern;

@Service
public class GeminiService {

    private static final Logger log = LoggerFactory.getLogger(GeminiService.class);
    private static final Pattern NUMBER_PATTERN = Pattern.compile("(\\d[\\d,]*)");

    private final ObjectMapper objectMapper;
    private final RestClient restClient;
    private final String apiKey;
    private final String model;
    private final String baseUrl;

    public GeminiService(
            ObjectMapper objectMapper,
            @Value("${gemini.api.key:}") String apiKey,
            @Value("${gemini.api.model:gemini-2.5-flash}") String model,
            @Value("${gemini.api.url:https://generativelanguage.googleapis.com/v1beta/models}") String baseUrl) {
        this.objectMapper = objectMapper;
        this.restClient = RestClient.create();
        this.apiKey = apiKey == null ? "" : apiKey.trim();
        this.model = model;
        this.baseUrl = baseUrl;
    }

    public ExtractedProfileDto extractProfileKeywords(String userMessage, String currentStep) {
        if (apiKey.isEmpty()) {
            log.warn("GEMINI_API_KEY is not set. Using local fallback extractor for step {}", currentStep);
            return fallbackExtract(userMessage, currentStep);
        }

        String prompt = buildPrompt(userMessage, currentStep);
        Map<String, Object> requestBody = Map.of(
                "contents", List.of(
                        Map.of("parts", List.of(Map.of("text", prompt)))
                ),
                "generationConfig", Map.of(
                        "temperature", 0.1,
                        "responseMimeType", "application/json"
                )
        );

        try {
            String url = String.format("%s/%s:generateContent?key=%s", baseUrl, model, apiKey);
            String responseBody = restClient.post()
                    .uri(url)
                    .contentType(MediaType.APPLICATION_JSON)
                    .body(requestBody)
                    .retrieve()
                    .body(String.class);

            if (responseBody == null || responseBody.isBlank()) {
                throw new IllegalStateException("Empty response from Gemini API");
            }

            JsonNode root = objectMapper.readTree(responseBody);
            JsonNode textNode = root.path("candidates").path(0)
                    .path("content").path("parts").path(0).path("text");

            if (textNode.isMissingNode() || textNode.asText().isBlank()) {
                throw new IllegalStateException("Missing candidate text in Gemini response");
            }

            return parseAndValidateJson(textNode.asText());
        } catch (Exception ex) {
            log.error("Gemini extraction failed ({}). Falling back to local extraction.", ex.getMessage());
            return fallbackExtract(userMessage, currentStep);
        }
    }

    public ExtractedProfileDto parseAndValidateJson(String rawJson) throws JsonProcessingException {
        String cleaned = rawJson.trim();
        if (cleaned.startsWith("```")) {
            cleaned = cleaned.replaceFirst("^```(?:json)?\\s*", "")
                    .replaceFirst("\\s*```$", "")
                    .trim();
        }

        ExtractedProfileDto dto = objectMapper.readValue(cleaned, ExtractedProfileDto.class);
        if (dto.getExpectedSalary() != null && dto.getExpectedSalary() < 0) {
            throw new IllegalArgumentException("expected_salary cannot be negative");
        }
        if (dto.getShift() != null && !dto.getShift().isBlank()) {
            dto.setShift(normalizeShift(dto.getShift()));
        }
        return dto;
    }

    private String buildPrompt(String userMessage, String currentStep) {
        return """
                You are a strict JSON keyword extractor for a job-matching assistant called JobSanthai.
                The candidate may answer in English, Tamil, or Tanglish (Tamil written in English).
                Current question step: %s
                Candidate message: "%s"

                Extract any mentioned job profile fields and return STRICT JSON ONLY (no markdown, no explanation) with these exact keys:
                {
                  "role": string or null,
                  "city": string or null,
                  "skills": comma-separated string or null,
                  "experience": string or null,
                  "shift": "full-time" | "part-time" | "internship" | null,
                  "expected_salary": integer monthly salary in INR or null
                }

                Rules:
                - Translate Tamil/Tanglish values into clean English keywords where appropriate (e.g., "திருச்சி" -> "Trichy", "முழு நேரம்" -> "full-time", "பகுதி நேரம்" -> "part-time").
                - If a salary is like "15k" or "15000", output 15000.
                - Only fill fields clearly present in the message (or directly answering the current step). Use null for anything not mentioned.
                """.formatted(currentStep, userMessage.replace("\"", "\\\""));
    }

    private ExtractedProfileDto fallbackExtract(String message, String currentStep) {
        ExtractedProfileDto dto = new ExtractedProfileDto();
        String trimmed = message == null ? "" : message.trim();
        if (trimmed.isEmpty()) return dto;

        switch (currentStep == null ? "" : currentStep.toUpperCase()) {
            case "ROLE" -> dto.setRole(trimmed);
            case "CITY" -> dto.setCity(normalizeCity(trimmed));
            case "SKILLS" -> dto.setSkills(trimmed);
            case "EXPERIENCE" -> dto.setExperience(trimmed);
            case "SHIFT" -> dto.setShift(normalizeShift(trimmed));
            case "EXPECTED_SALARY" -> dto.setExpectedSalary(parseSalary(trimmed));
            default -> {
                // No-op for non-profile steps
            }
        }
        return dto;
    }

    private String normalizeCity(String input) {
        String lower = input.toLowerCase();
        if (lower.contains("திருச்சி") || lower.contains("trichy") || lower.contains("tiruchirappalli")) {
            return "Trichy";
        }
        if (lower.contains("தஞ்சாவூர்") || lower.contains("thanjavur")) {
            return "Thanjavur";
        }
        if (lower.contains("கரூர்") || lower.contains("karur")) {
            return "Karur";
        }
        if (lower.contains("புதுக்கோட்டை") || lower.contains("pudukkottai")) {
            return "Pudukkottai";
        }
        if (lower.contains("மதுரை") || lower.contains("madurai")) {
            return "Madurai";
        }
        return input;
    }

    private String normalizeShift(String input) {
        String lower = input.toLowerCase();
        if (lower.contains("part") || lower.contains("பகுதி")) {
            return "part-time";
        }
        if (lower.contains("intern") || lower.contains("பயிற்சி")) {
            return "internship";
        }
        if (lower.contains("full") || lower.contains("முழு")) {
            return "full-time";
        }
        return input.trim();
    }

    private Integer parseSalary(String input) {
        String lower = input.toLowerCase().replaceAll("\\s+", "");
        Matcher m = NUMBER_PATTERN.matcher(lower);
        if (!m.find()) return null;
        int value = Integer.parseInt(m.group(1).replace(",", ""));
        if (lower.contains("k") && value < 1000) {
            value *= 1000;
        }
        return value;
    }
}
